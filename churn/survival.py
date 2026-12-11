"""Survival evaluation with right censoring (project #031).

- Kaplan–Meier with Greenwood variance (and the censoring distribution G for inverse-probability weights).
- Harrell's concordance index.
- At a horizon τ: IPCW Brier score (Graf et al. 1999), cumulative/dynamic AUC with IPCW (Uno et al. 2007), and
  calibration by risk decile against the Kaplan–Meier risk inside each decile.
"""
from __future__ import annotations

import numpy as np


def kaplan_meier(T: np.ndarray, E: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Event times, S(t) just after each, and Greenwood standard error."""
    T, E = np.asarray(T, float), np.asarray(E, bool)
    times = np.unique(T[E])
    S, var_sum, s = [], 0.0, 1.0
    se = []
    for t in times:
        n = np.sum(T >= t)
        d = np.sum((T == t) & E)
        s *= 1 - d / n
        var_sum += d / (n * (n - d)) if n > d else 0.0
        S.append(s)
        se.append(s * np.sqrt(var_sum))
    return times, np.array(S), np.array(se)


def step(times: np.ndarray, S: np.ndarray, t) -> np.ndarray:
    """Right-continuous step function S evaluated at t (S = 1 before the first time)."""
    idx = np.searchsorted(times, np.atleast_1d(t), side="right") - 1
    return np.where(idx >= 0, S[np.clip(idx, 0, None)], 1.0)


def censoring_survival(T, E):
    """KM of the censoring time (censorings are the 'events')."""
    return kaplan_meier(T, ~np.asarray(E, bool))[:2]


def concordance(T, E, risk) -> float:
    """Harrell's C: among comparable pairs (the earlier time is an event), share where the higher risk fails first."""
    T, E, r = np.asarray(T, float), np.asarray(E, bool), np.asarray(risk, float)
    num = den = 0.0
    for i in np.nonzero(E)[0]:
        later = T > T[i]
        den += later.sum()
        num += (r[i] > r[later]).sum() + 0.5 * (r[i] == r[later]).sum()
    return float(num / den)


def ipcw_brier(T, E, p_event, tau: float, G=None) -> float:
    """Brier score at τ for predicted P(T ≤ τ), with inverse-probability-of-censoring weights."""
    T, E, p = np.asarray(T, float), np.asarray(E, bool), np.asarray(p_event, float)
    gt, gs = censoring_survival(T, E) if G is None else G
    g_T = np.maximum(step(gt, gs, T - 1e-9), 1e-6)
    g_tau = max(float(step(gt, gs, tau)[0]), 1e-6)
    died = (T <= tau) & E
    alive = T > tau
    return float(np.mean(died * (1 - p) ** 2 / g_T + alive * p ** 2 / g_tau))


def td_auc(T, E, risk, tau: float, G=None) -> float:
    """Cumulative/dynamic AUC at τ: cases T ≤ τ with an event (weighted 1/G(T−)), controls T > τ."""
    T, E, r = np.asarray(T, float), np.asarray(E, bool), np.asarray(risk, float)
    gt, gs = censoring_survival(T, E) if G is None else G
    cases = np.nonzero((T <= tau) & E)[0]
    ctrl = np.nonzero(T > tau)[0]
    if len(cases) == 0 or len(ctrl) == 0:
        return float("nan")
    w = 1 / np.maximum(step(gt, gs, T[cases] - 1e-9), 1e-6)
    rc = np.sort(r[ctrl])
    greater = np.searchsorted(rc, r[cases], side="left")
    ties = np.searchsorted(rc, r[cases], side="right") - greater
    conc = (greater + 0.5 * ties) / len(ctrl)
    return float(np.sum(w * conc) / np.sum(w))


def calibration_deciles(T, E, p_event, tau: float, k: int = 10) -> list[dict]:
    T, E, p = np.asarray(T, float), np.asarray(E, bool), np.asarray(p_event, float)
    edges = np.quantile(p, np.linspace(0, 1, k + 1))
    b = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, k - 1)
    out = []
    for j in range(k):
        s = b == j
        if s.sum() < 5:
            continue
        times, S, se = kaplan_meier(T[s], E[s])
        surv = float(step(times, S, tau)[0])
        sd = float(step(times, se, tau)[0]) if len(times) else 0.0
        out.append({"pred": float(p[s].mean()), "obs": 1 - surv, "lo": max(0.0, 1 - surv - 1.96 * sd),
                    "hi": min(1.0, 1 - surv + 1.96 * sd), "n": int(s.sum())})
    return out
