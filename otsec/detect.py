"""Attack alarms on an industrial control system from process data (project #035).

HAI 21.03 records 79 tags (the report says 78) of a boiler (P1), a turbine (P2), a water-treatment loop (P3) and a hardware-in-the-loop
power-plant simulator (P4) once per second. The attack files hold 50 labelled attacks in which the attacker changes set
points or spoofs sensor values through the controllers. A detector turns the tags into a score per second; a threshold
on the score turns it into alarm seconds; consecutive alarm seconds (allowing short gaps) form one alarm, the unit an
operator acknowledges.

Detectors here:
  limits - the largest excursion of any tag outside the range seen in normal training data (what a DCS high/low alarm
           does), in standard deviations;
  spe    - squared prediction error of a principal component model of the standardized tags (Q statistic of
           multivariate statistical process control, Jackson and Mudholkar 1979): how far the tags are from the
           correlation structure of normal operation, whatever the individual levels;
  spe30  - the same, averaged over 30 seconds.

Evaluation follows the critique of point-adjusted scores (Kim et al., AAAI 2022): point-wise precision and recall,
the point-adjusted F1 that marks a whole attack as found when one second is, the attacks found, the delay to the first
alarm and, above all, false alarms per day during normal operation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LABELS = ["attack", "attack_P1", "attack_P2", "attack_P3"]
GRACE = 60          # seconds after an attack ends during which an alarm still counts as caused by it
MERGE = 60          # alarm seconds separated by less than this are one alarm


def load(path) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = pd.read_csv(path)
    labels = d[[c for c in LABELS if c in d]].astype(np.int8) if "attack" in d else pd.DataFrame(
        {"attack": np.zeros(len(d), np.int8)})
    x = d.drop(columns=["time"] + [c for c in LABELS if c in d]).astype(np.float32)
    return x, labels


def runs(mask) -> tuple[np.ndarray, np.ndarray]:
    """Start and end index (inclusive) of each run of True."""
    m = np.asarray(mask, bool).astype(np.int8)
    d = np.diff(np.r_[0, m, 0])
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1


def alarms(alarm, merge: int = MERGE) -> tuple[np.ndarray, np.ndarray]:
    """Alarm episodes: runs of alarm seconds with gaps shorter than `merge` seconds closed."""
    s, e = runs(alarm)
    if len(s) == 0:
        return s, e
    keep = np.r_[True, (s[1:] - e[:-1] - 1) >= merge]
    return s[keep], np.r_[e[np.flatnonzero(keep)[1:] - 1], e[-1]]


class Scaler:
    def __init__(self, x: pd.DataFrame, min_sd: float = 1e-6):
        sd = x.std()
        self.cols = list(sd.index[sd > min_sd])
        self.mu, self.sd = x[self.cols].mean().values, sd[self.cols].values

    def __call__(self, x: pd.DataFrame) -> np.ndarray:
        return ((x[self.cols].values - self.mu) / self.sd).astype(np.float32)


class Limits:
    """Largest standardized excursion outside the training range (<= 0 inside it)."""

    def __init__(self, z: np.ndarray):
        self.lo, self.hi = z.min(0), z.max(0)

    def score(self, z: np.ndarray) -> np.ndarray:
        return np.maximum(z - self.hi, self.lo - z).max(1)

    def tag(self, z: np.ndarray) -> np.ndarray:
        return np.maximum(z - self.hi, self.lo - z).argmax(1)


class SPE:
    """Q statistic of a PCA model keeping `var` of the variance."""

    def __init__(self, z: np.ndarray, var: float = 0.99, step: int = 5):
        zz = z[::step].astype(np.float64)
        _, s, vt = np.linalg.svd(zz - zz.mean(0), full_matrices=False)
        frac = np.cumsum(s ** 2) / np.sum(s ** 2)
        self.k = int(np.searchsorted(frac, var) + 1)
        self.p, self.mean = vt[: self.k].T.astype(np.float32), zz.mean(0).astype(np.float32)

    def residual(self, z: np.ndarray) -> np.ndarray:
        c = z - self.mean
        return c - (c @ self.p) @ self.p.T

    def score(self, z: np.ndarray) -> np.ndarray:
        r = self.residual(z)
        return np.einsum("ij,ij->i", r, r)


def smooth(score, window: int) -> np.ndarray:
    """Trailing mean (causal: uses only the past)."""
    c = np.cumsum(np.r_[0.0, np.asarray(score, float)])
    i = np.arange(1, len(score) + 1)
    lo = np.maximum(i - window, 0)
    return (c[i] - c[lo]) / (i - lo)


def evaluate(score, threshold: float, y, grace: int = GRACE, merge: int = MERGE) -> dict:
    """Alarm-level and point-level results of one file.

    An attack is found when an alarm episode starts between its first second and `grace` seconds after its last: an
    alarm already on before the attack does not count, so a stuck alarm cannot find everything. False alarms are the
    alarm episodes formed by alarm seconds outside every attack window [start, end + grace]."""
    y = np.asarray(y, bool)
    a = np.asarray(score) > threshold
    n = len(y)
    s_att, e_att = runs(y)
    window = y.copy()
    for s, e in zip(s_att, e_att):
        window[s:min(e + grace, n - 1) + 1] = True
    s_al, _ = alarms(a, merge)
    found, delays = [], []
    for s, e in zip(s_att, e_att):
        onset = s_al[(s_al >= s) & (s_al <= min(e + grace, n - 1))]
        found.append(len(onset) > 0)
        delays.append(int(onset[0] - s) if len(onset) else None)
    false_s, _ = alarms(a & ~window, merge)
    normal_seconds = int((~window).sum())
    tp, fp, fn = int((a & y).sum()), int((a & ~y).sum()), int((~a & y).sum())
    pa = a.copy()
    for s, e in zip(s_att, e_att):
        if a[s:e + 1].any():
            pa[s:e + 1] = True
    tpa, fpa, fna = int((pa & y).sum()), int((pa & ~y).sum()), int((~pa & y).sum())
    return {"attacks": len(s_att), "found": int(sum(found)), "found_mask": found, "delays": delays,
            "alarms": len(s_al), "false_alarms": len(false_s), "normal_seconds": normal_seconds,
            "alarm_seconds_normal": int((a & ~window).sum()),
            "tp": tp, "fp": fp, "fn": fn, "tp_pa": tpa, "fp_pa": fpa, "fn_pa": fna}


def f1(tp: int, fp: int, fn: int) -> float:
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def pool(results: list[dict]) -> dict:
    """Combine per-file results: attacks found, false alarms per day of normal operation, point F1 and point-adjusted F1."""
    s = {k: sum(r[k] for r in results) for k in ("attacks", "found", "alarms", "false_alarms", "normal_seconds",
                                                 "alarm_seconds_normal", "tp", "fp", "fn", "tp_pa", "fp_pa", "fn_pa")}
    delays = [d for r in results for d in r["delays"] if d is not None]
    days = s["normal_seconds"] / 86400
    return {"attacks": s["attacks"], "found": s["found"], "recall_events": s["found"] / s["attacks"],
            "false_alarms": s["false_alarms"], "false_per_day": s["false_alarms"] / days,
            "alarm_time_normal": s["alarm_seconds_normal"] / s["normal_seconds"],
            "precision": s["tp"] / (s["tp"] + s["fp"]) if s["tp"] + s["fp"] else 0.0,
            "recall": s["tp"] / (s["tp"] + s["fn"]), "f1": f1(s["tp"], s["fp"], s["fn"]),
            "f1_pa": f1(s["tp_pa"], s["fp_pa"], s["fn_pa"]),
            "delay_median": float(np.median(delays)) if delays else None}


def threshold_for_rate(normal_score, per_day: float, merge: int = MERGE, grid: int = 400) -> float:
    """Lowest threshold whose alarm episodes on alarm-free data stay at or below `per_day` per day."""
    s = np.asarray(normal_score, float)
    days = len(s) / 86400
    qs = np.unique(np.quantile(s, 1 - np.logspace(-1, -7, grid)))
    for th in qs:
        if len(alarms(s > th, merge)[0]) / days <= per_day:
            return float(th)
    return float(s.max())
