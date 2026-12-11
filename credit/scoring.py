"""Discrimination and calibration of probability-of-default models (project #040).

- DeLong et al. (1988) variance of the AUC and of the difference of two correlated AUCs, via the fast algorithm of
  Sun & Xu (2014) (mid-ranks).
- Brier score with the Murphy (1973) decomposition on quantile bins: Brier ≈ reliability − resolution + uncertainty
  (exact up to the within-bin variance of the forecasts, reported as the residual).
- Calibration-in-the-large (intercept with the slope fixed at 1) and calibration slope (logistic recalibration of the
  outcome on logit p), Spiegelhalter's z, expected calibration error, reliability bins with Wilson intervals.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, stats


def _midrank(x: np.ndarray) -> np.ndarray:
    return stats.rankdata(x, method="average")


def delong(y: np.ndarray, *scores: np.ndarray) -> dict:
    """AUCs and their DeLong covariance for one or more scores on the same cases."""
    y = np.asarray(y).astype(bool)
    pos, neg = np.nonzero(y)[0], np.nonzero(~y)[0]
    m, n = len(pos), len(neg)
    aucs, v10, v01 = [], [], []
    for s in scores:
        s = np.asarray(s, float)
        tx, ty, tz = _midrank(s[pos]), _midrank(s[neg]), _midrank(np.r_[s[pos], s[neg]])
        auc = (tz[:m].sum() - m * (m + 1) / 2) / (m * n)
        aucs.append(auc)
        v10.append((tz[:m] - tx) / n)
        v01.append(1 - (tz[m:] - ty) / m)
    s10, s01 = np.atleast_2d(np.cov(np.array(v10))), np.atleast_2d(np.cov(np.array(v01)))
    cov = s10 / m + s01 / n
    out = {"auc": [float(a) for a in aucs], "se": [float(np.sqrt(cov[i, i])) for i in range(len(scores))]}
    if len(scores) == 2:
        d = aucs[1] - aucs[0]
        se = float(np.sqrt(cov[0, 0] + cov[1, 1] - 2 * cov[0, 1]))
        out.update({"diff": float(d), "diff_se": se, "diff_ci": [float(d - 1.96 * se), float(d + 1.96 * se)],
                    "p": float(2 * stats.norm.sf(abs(d) / se)) if se > 0 else 1.0})
    return out


def auc_ci(y, s) -> list[float]:
    r = delong(y, s)
    return [r["auc"][0] - 1.96 * r["se"][0], r["auc"][0] + 1.96 * r["se"][0]]


def quantile_bins(p: np.ndarray, k: int = 10) -> np.ndarray:
    edges = np.unique(np.quantile(p, np.linspace(0, 1, k + 1)))
    return np.clip(np.searchsorted(edges, p, side="right") - 1, 0, len(edges) - 2)


def brier_murphy(y, p, k: int = 10) -> dict:
    y, p = np.asarray(y, float), np.asarray(p, float)
    b = quantile_bins(p, k)
    ybar = y.mean()
    rel = res = 0.0
    for j in np.unique(b):
        s = b == j
        w = s.mean()
        rel += w * (p[s].mean() - y[s].mean()) ** 2
        res += w * (y[s].mean() - ybar) ** 2
    unc = ybar * (1 - ybar)
    brier = float(np.mean((p - y) ** 2))
    return {"brier": brier, "reliability": float(rel), "resolution": float(res), "uncertainty": float(unc),
            "residual": float(brier - (rel - res + unc)), "skill": float(1 - brier / unc)}


def ece(y, p, k: int = 10) -> float:
    y, p = np.asarray(y, float), np.asarray(p, float)
    b = quantile_bins(p, k)
    return float(sum((b == j).mean() * abs(p[b == j].mean() - y[b == j].mean()) for j in np.unique(b)))


def wilson(k: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (np.nan, np.nan)
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (float(c - h), float(c + h))


def reliability(y, p, k: int = 10) -> list[dict]:
    y, p = np.asarray(y, float), np.asarray(p, float)
    b = quantile_bins(p, k)
    out = []
    for j in np.unique(b):
        s = b == j
        lo, hi = wilson(y[s].sum(), int(s.sum()))
        out.append({"pred": float(p[s].mean()), "obs": float(y[s].mean()), "lo": lo, "hi": hi, "n": int(s.sum())})
    return out


def _logit(p):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return np.log(p / (1 - p))


def calibration_line(y, p) -> dict:
    """Calibration slope (logit-linear recalibration) and calibration-in-the-large (offset model)."""
    y, z = np.asarray(y, float), _logit(np.asarray(p, float))

    def nll(theta, slope_free):
        a, b = (theta[0], theta[1]) if slope_free else (theta[0], 1.0)
        eta = a + b * z
        return float(np.sum(np.logaddexp(0, eta) - y * eta))

    full = optimize.minimize(nll, [0.0, 1.0], args=(True,), method="BFGS")
    off = optimize.minimize(nll, [0.0], args=(False,), method="BFGS")
    se = np.sqrt(np.diag(full.hess_inv))
    pf = 1 / (1 + np.exp(-(off.x[0] + z)))
    se_int = float(1 / np.sqrt(np.sum(pf * (1 - pf))))          # Fisher information of the offset-only model
    return {"intercept": float(off.x[0]), "intercept_se": se_int,
            "intercept_ci": [float(off.x[0] - 1.96 * se_int), float(off.x[0] + 1.96 * se_int)],
            "slope": float(full.x[1]), "slope_se": float(se[1]),
            "slope_ci": [float(full.x[1] - 1.96 * se[1]), float(full.x[1] + 1.96 * se[1])]}


def spiegelhalter(y, p) -> dict:
    y, p = np.asarray(y, float), np.asarray(p, float)
    num = np.sum((y - p) * (1 - 2 * p))
    den = np.sqrt(np.sum((1 - 2 * p) ** 2 * p * (1 - p)))
    z = num / den
    return {"z": float(z), "p": float(2 * stats.norm.sf(abs(z)))}


def ks(y, s) -> float:
    y, s = np.asarray(y).astype(bool), np.asarray(s, float)
    return float(stats.ks_2samp(s[y], s[~y]).statistic)


def capture(y, s, share: float = 0.2) -> float:
    """Share of all defaults among the top `share` of cases by score."""
    y, s = np.asarray(y, float), np.asarray(s, float)
    k = int(round(share * len(s)))
    top = np.argsort(-s, kind="stable")[:k]
    return float(y[top].sum() / y.sum())
