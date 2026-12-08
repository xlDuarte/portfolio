"""Hierarchical demand forecasts and their reconciliation (#062).

Hierarchy: total → brand → SKU (weekly sales). With S the summing matrix (n × m: every series as a sum of the m
bottom series) and ŷ the n incoherent base forecasts, a linear reconciliation is ỹ = S G ŷ. With W the covariance of
the base forecast errors, the minimum-trace solution (Wickramasuriya, Athanasopoulos and Hyndman, 2019) is
    G = (S' W⁻¹ S)⁻¹ S' W⁻¹,
the unbiased reconciliation with the smallest total error variance. Choices of W give the classic methods:
- OLS: W = I.
- WLS (structural): W = diag(S 1), the number of SKUs under each node.
- WLS (variance): W = diag of the in-sample one-step residual variances.
- MinT (shrink): W = shrinkage of the residual covariance towards its diagonal (Schäfer and Strimmer, 2005).
Bottom-up (G = [0 | I]) and top-down by historical proportions are kept as references.
Base forecasts: simple exponential smoothing per series, α chosen on a grid by in-sample one-step squared error
(vectorised over series).
"""
from __future__ import annotations

import numpy as np

ALPHAS = np.linspace(0.02, 0.98, 49)
METHODS = ("base", "bottom-up", "top-down", "OLS", "WLS estrutural", "WLS variância", "MinT shrink")


def summing_matrix(groups: list[str]) -> tuple[np.ndarray, list[str], list[str]]:
    """groups: brand label of each bottom series. Rows: total, brands (sorted), then the bottom series."""
    brands = sorted(set(groups), key=lambda b: (len(b), b))
    m = len(groups)
    rows = [np.ones(m)] + [np.array([g == b for g in groups], float) for b in brands] + list(np.eye(m))
    levels = ["total"] + ["marca"] * len(brands) + ["SKU"] * m
    return np.vstack(rows), levels, brands


def ses(Y: np.ndarray, alphas: np.ndarray = ALPHAS) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Simple exponential smoothing for each column of Y (T × n). Returns the next-period forecast, the chosen α,
    and the in-sample one-step residuals (T−1 × n) for that α. Level initialised at the first observation."""
    T, n = Y.shape
    A = alphas[:, None]
    level = np.repeat(Y[0][None, :], len(alphas), axis=0)
    sse = np.zeros((len(alphas), n))
    resid = np.empty((T - 1, len(alphas), n))
    for t in range(1, T):
        e = Y[t] - level
        resid[t - 1] = e
        sse += e ** 2
        level = level + A * e
    best = sse.argmin(0)
    cols = np.arange(n)
    return level[best, cols], alphas[best], resid[:, best, cols]


def shrink_cov(E: np.ndarray) -> tuple[np.ndarray, float]:
    """Schäfer–Strimmer shrinkage of the covariance of residuals E (T × n) towards its diagonal, as used for MinT."""
    T, n = E.shape
    E = E - E.mean(0)
    S = E.T @ E / T
    sd = np.sqrt(np.diag(S))
    sd[sd == 0] = 1e-12
    Z = E / sd
    R = Z.T @ Z / T
    W = Z * Z
    var_r = (W.T @ W / T - R ** 2) * T / (T - 1) ** 2  # Var of each sample correlation
    off = ~np.eye(n, dtype=bool)
    lam = float(np.clip(var_r[off].sum() / (R[off] ** 2).sum(), 0, 1))
    Rs = (1 - lam) * R
    np.fill_diagonal(Rs, 1.0)
    return Rs * np.outer(sd, sd), lam


def g_matrix(S: np.ndarray, W: np.ndarray) -> np.ndarray:
    Wi = np.linalg.pinv(W) if W.ndim == 2 else np.diag(1 / W)
    return np.linalg.solve(S.T @ Wi @ S, S.T @ Wi)


def reconcile(S: np.ndarray, base: np.ndarray, resid: np.ndarray, hist_bottom: np.ndarray) -> dict:
    """All methods for one origin. base: n base forecasts; resid: in-sample one-step residuals (T × n);
    hist_bottom: bottom history (T × m) for top-down proportions."""
    n, m = S.shape
    out = {"base": base.copy()}
    Gbu = np.hstack([np.zeros((m, n - m)), np.eye(m)])
    out["bottom-up"] = S @ Gbu @ base
    tot = hist_bottom.sum()
    p = hist_bottom.sum(0) / tot if tot > 0 else np.full(m, 1 / m)
    out["top-down"] = S @ (p * base[0])
    out["OLS"] = S @ g_matrix(S, np.ones(n)) @ base
    out["WLS estrutural"] = S @ g_matrix(S, S.sum(1)) @ base
    v = resid.var(0)
    v[v <= 0] = v[v > 0].min() if (v > 0).any() else 1.0
    out["WLS variância"] = S @ g_matrix(S, v) @ base
    W, lam = shrink_cov(resid)
    out["MinT shrink"] = S @ g_matrix(S, W) @ base
    out["_lambda"] = lam
    return out


def mase_scale(Y: np.ndarray) -> np.ndarray:
    """In-sample MAE of the one-step naive forecast per column (zero-safe)."""
    s = np.abs(np.diff(Y, axis=0)).mean(0)
    s[s == 0] = np.nan
    return s
