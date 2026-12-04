"""Tool life in face milling (#066, #096), on the NASA/UC Berkeley milling data (Agogino & Goebel, 2007).

16 cases: depth of cut (0.75 or 1.5 mm) × feed (0.25 or 0.5) × material (code 1 or 2), twice each, cut until the
flank wear VB passed the end-of-life range. Case 6 has a single run and no wear reading, so the code-2/deep/slow cell
has one replicate.

Life to a wear criterion: VB is measured with noise (it sometimes goes down between runs), so it is first made
non-decreasing in time by isotonic regression (pool adjacent violators) and then interpolated linearly at the
criterion. The 2³ factorial is analysed in log life, where Taylor's extended equation T = K f^(−a) d^(−b) is linear;
with two levels per factor the main effects give the exponents directly, a = −β_f / ln 2 for the coded effect β_f
of doubling the feed. The replicates give a pure-error estimate of the noise with its own degrees of freedom, so the
confidence intervals do not depend on assuming which interactions are zero.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from scipy import stats

FACTORS = ("DOC", "feed", "material")
LOW = {"DOC": 0.75, "feed": 0.25, "material": 1}


def isotonic(y: np.ndarray, w: np.ndarray | None = None) -> np.ndarray:
    """Least-squares non-decreasing fit (pool adjacent violators)."""
    y = np.asarray(y, float)
    w = np.ones_like(y) if w is None else np.asarray(w, float)
    vals, wts, cnt = [], [], []
    for yi, wi in zip(y, w):
        vals.append(yi); wts.append(wi); cnt.append(1)
        while len(vals) > 1 and vals[-2] > vals[-1]:
            v = (vals[-2] * wts[-2] + vals[-1] * wts[-1]) / (wts[-2] + wts[-1])
            vals[-2:] = [v]; wts[-2:] = [wts[-2] + wts[-1]]; cnt[-2:] = [cnt[-2] + cnt[-1]]
    return np.repeat(vals, cnt)


def life_at(time: np.ndarray, vb: np.ndarray, criterion: float) -> float:
    """Cutting time at which the isotonic wear curve reaches `criterion` (NaN if it never does)."""
    ok = ~np.isnan(vb)
    t, v = np.asarray(time, float)[ok], isotonic(np.asarray(vb, float)[ok])
    if len(t) < 2 or v[-1] < criterion:
        return float("nan")
    k = int(np.argmax(v >= criterion))
    if k == 0:
        return float(t[0])
    return float(t[k - 1] + (criterion - v[k - 1]) * (t[k] - t[k - 1]) / (v[k] - v[k - 1]))


def lives(df: pd.DataFrame, criterion: float) -> pd.DataFrame:
    rows = []
    for case, g in df.sort_values(["case", "time"]).groupby("case"):
        rows.append({"case": int(case), **{f: g[f].iloc[0] for f in FACTORS},
                     "life": life_at(g.time.to_numpy(), g.VB.to_numpy(), criterion), "runs": len(g),
                     "readings": int(g.VB.notna().sum())})
    return pd.DataFrame(rows)


def coded(df: pd.DataFrame) -> np.ndarray:
    """±1 coding: −1 at the low level of each factor (shallow, slow, material 1)."""
    return np.column_stack([np.where(df[f] == LOW[f], -1.0, 1.0) for f in FACTORS])


TERMS = ["I", "A", "B", "C", "AB", "AC", "BC", "ABC"]          # A = depth, B = feed, C = material


def design_matrix(x: np.ndarray) -> np.ndarray:
    cols = [np.ones(len(x))]
    for r in (1, 2, 3):
        for comb in itertools.combinations(range(3), r):
            cols.append(np.prod(x[:, comb], axis=1))
    return np.column_stack(cols)


def factorial(df: pd.DataFrame, response: str = "life") -> dict:
    """Full 2³ model in log(response): coefficients (half-effects), pure-error SE, t, p and 95 % CI.

    The full model has one parameter per cell, so its residuals are exactly the within-cell (pure) error."""
    d = df[np.isfinite(df[response])]
    x = coded(d)
    X = design_matrix(x)
    y = np.log(d[response].to_numpy())
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    dof = len(y) - X.shape[1]
    s2 = float(res @ res / dof)
    cov = s2 * np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    t = beta / se
    q = stats.t.ppf(0.975, dof)
    return {"terms": TERMS, "beta": beta, "se": se, "t": t, "p": 2 * stats.t.sf(np.abs(t), dof),
            "lo": beta - q * se, "hi": beta + q * se, "dof": dof, "sigma": float(np.sqrt(s2)), "n": len(y),
            "cov": cov, "X": X, "y": y}


def cell_means(fit: dict) -> pd.DataFrame:
    """Predicted log life and its SE for the 8 cells."""
    rows = []
    for c in itertools.product((-1.0, 1.0), repeat=3):
        X = design_matrix(np.array([c]))[0]
        m = float(X @ fit["beta"])
        rows.append({"A": c[0], "B": c[1], "C": c[2], "log_life": m, "se": float(np.sqrt(X @ fit["cov"] @ X))})
    return pd.DataFrame(rows)


def taylor(df: pd.DataFrame) -> dict:
    """Extended Taylor per material, T = K f^(−a) d^(−b): additive model in log T with material-specific intercepts
    and common exponents (the factorial shows the exponents do not differ significantly by material).

    Returns the exponents with 95 % CIs and the residual log-sd (with its dof)."""
    d = df[np.isfinite(df.life)]
    y = np.log(d.life.to_numpy())
    X = np.column_stack([np.ones(len(d)), (d.material != LOW["material"]).astype(float),
                         -np.log(d.feed.to_numpy()), -np.log(d.DOC.to_numpy())])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    dof = len(y) - X.shape[1]
    s2 = float(res @ res / dof)
    cov = s2 * np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    q = stats.t.ppf(0.975, dof)
    out = {"a": float(beta[2]), "b": float(beta[3]), "a_ci": [float(beta[2] - q * se[2]), float(beta[2] + q * se[2])],
           "b_ci": [float(beta[3] - q * se[3]), float(beta[3] + q * se[3])],
           "material_ratio": float(np.exp(beta[1])),
           "material_ratio_ci": [float(np.exp(beta[1] - q * se[1])), float(np.exp(beta[1] + q * se[1]))],
           "logK": [float(beta[0]), float(beta[0] + beta[1])], "sigma": float(np.sqrt(s2)), "dof": dof,
           "beta": beta, "cov": cov}
    return out


def taylor_life(tf: dict, feed: float, doc: float, material: int) -> float:
    """Median life (minutes of cut) predicted by the extended Taylor fit."""
    return float(np.exp(tf["logK"][material != LOW["material"]] - tf["a"] * np.log(feed) - tf["b"] * np.log(doc)))


def tools_used(minutes: np.ndarray, med_life: float, sigma: float, n_sims: int, rng) -> np.ndarray:
    """Tools consumed to cut `minutes` (a vector of period workloads, cumulated) with lognormal lives: a renewal
    process. Each period's count is how many tools ended their life inside it; the tool in the spindle carries over.

    Returns an (n_sims, periods) integer array."""
    total = np.cumsum(minutes)
    out = np.zeros((n_sims, len(minutes)), int)
    for s in range(n_sims):
        t, k = 0.0, 0
        ends = []
        while t < total[-1]:
            t += med_life * np.exp(sigma * rng.standard_normal())
            if t <= total[-1]:
                ends.append(t)
        out[s] = np.bincount(np.searchsorted(total, ends, side="left"), minlength=len(minutes))[:len(minutes)]
    return out


def cost_per_volume(life: np.ndarray, mrr: np.ndarray, machine_rate: float, tool_cost: float,
                    change_min: float) -> np.ndarray:
    """Cost per cm³ removed (Gilbert's machining economics without the handling time):
    (machine rate per minute × (1 + change time / life) + tool cost / life) / MRR."""
    return (machine_rate / 60 * (1 + change_min / life) + tool_cost / life) / mrr
