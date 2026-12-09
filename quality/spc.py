"""Attribute control charts and sequential detection for a pass/fail process (#015, #092).

#015 — daily subgroups (n_i entities, d_i fails):
- p chart with variable 3σ limits p̄ ± 3√(p̄(1−p̄)/n_i).
- Beta-binomial: d_i ~ Binomial(n_i, π_i), π_i ~ Beta(α, β); intra-day correlation ρ = 1/(α+β+1). Tested against the
  binomial (ρ = 0) by a likelihood ratio whose null distribution is the 50:50 mixture of χ²₀ and χ²₁ (boundary).
- Laney p′ chart: z-scores of the p chart, scaled by σ_z = MR̄/1.128 from their moving ranges.
#092 — the same process entity by entity, in time order:
- Bernoulli CUSUM (Reynolds and Stoumbos, 1999): S_t = max(0, S_{t−1} + y_t ln(p1/p0) + (1−y_t) ln((1−p1)/(1−p0))),
  signal at S_t ≥ h. Bernoulli EWMA as a comparison; Shewhart p chart on daily subgroups.
- Run lengths measured by simulation (in entities), in control at p0 and out of control at p1, also under the
  day-to-day overdispersion estimated in #015.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, special, stats


# ---------------------------------------------------------------- #015
def p_chart(n: np.ndarray, d: np.ndarray, pbar: float | None = None) -> dict:
    n, d = np.asarray(n, float), np.asarray(d, float)
    pbar = d.sum() / n.sum() if pbar is None else pbar
    s = np.sqrt(pbar * (1 - pbar) / n)
    p = d / n
    return {"p": p, "pbar": pbar, "ucl": pbar + 3 * s, "lcl": np.maximum(pbar - 3 * s, 0), "z": (p - pbar) / s}


def laney(n, d, pbar=None) -> dict:
    c = p_chart(n, d, pbar)
    z = c["z"]
    sigma_z = np.mean(np.abs(np.diff(z))) / 1.128
    s = np.sqrt(c["pbar"] * (1 - c["pbar"]) / np.asarray(n, float)) * sigma_z
    return {**c, "sigma_z": float(sigma_z), "ucl": c["pbar"] + 3 * s, "lcl": np.maximum(c["pbar"] - 3 * s, 0)}


def betabinom_ll(params, n, d):
    a, b = params
    return (special.gammaln(n + 1) - special.gammaln(d + 1) - special.gammaln(n - d + 1)
            + special.betaln(d + a, n - d + b) - special.betaln(a, b))


def fit_betabinom(n, d) -> dict:
    n, d = np.asarray(n, float), np.asarray(d, float)
    p0 = d.sum() / n.sum()

    def nll(lp):
        return -betabinom_ll(np.exp(lp), n, d).sum()
    start = np.log([p0 * 20, (1 - p0) * 20])
    res = optimize.minimize(nll, start, method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-9})
    a, b = np.exp(res.x)
    ll_bb = -res.fun
    ll_bin = stats.binom.logpmf(d, n, p0).sum()
    lr = max(2 * (ll_bb - ll_bin), 0.0)
    return {"alpha": float(a), "beta": float(b), "mean": float(a / (a + b)), "rho": float(1 / (a + b + 1)),
            "lr": float(lr), "p_value": float(0.5 * stats.chi2.sf(lr, 1)) if lr > 0 else 0.5,
            "ll_bb": float(ll_bb), "ll_bin": float(ll_bin)}


def runs_test(y: np.ndarray) -> dict:
    """Wald–Wolfowitz runs test on a 0/1 sequence (clustering of fails gives too few runs)."""
    y = np.asarray(y, int)
    n1, n0 = y.sum(), len(y) - y.sum()
    runs = 1 + int((np.diff(y) != 0).sum())
    mu = 2 * n1 * n0 / (n1 + n0) + 1
    var = 2 * n1 * n0 * (2 * n1 * n0 - n1 - n0) / ((n1 + n0) ** 2 * (n1 + n0 - 1))
    z = (runs - mu) / np.sqrt(var)
    return {"runs": runs, "expected": float(mu), "z": float(z), "p_value": float(2 * stats.norm.sf(abs(z)))}


# ---------------------------------------------------------------- #092
def cusum_path(y: np.ndarray, p0: float, p1: float) -> np.ndarray:
    a, b = np.log(p1 / p0), np.log((1 - p1) / (1 - p0))
    s = np.empty(len(y))
    acc = 0.0
    for t, v in enumerate(y):
        acc = max(0.0, acc + (a if v else b))
        s[t] = acc
    return s


def ewma_path(y: np.ndarray, p0: float, lam: float) -> np.ndarray:
    z = np.empty(len(y))
    acc = p0
    for t, v in enumerate(y):
        acc = lam * v + (1 - lam) * acc
        z[t] = acc
    return z


def ewma_limit(p0: float, lam: float, L: float) -> float:
    return p0 + L * np.sqrt(p0 * (1 - p0) * lam / (2 - lam))


def _first_cross(paths: np.ndarray, h: float) -> np.ndarray:
    hit = paths >= h
    rl = np.where(hit.any(1), hit.argmax(1) + 1, paths.shape[1])
    return rl


def _sim_bernoulli(p, n_rep: int, length: int, rng, rho: float = 0.0, day_size: float = 18.0) -> np.ndarray:
    """0/1 matrix (n_rep × length). With rho > 0, consecutive blocks of ~day_size entities share a Beta(α, β) rate
    with mean p and intra-block correlation rho (the beta-binomial day effect)."""
    if rho <= 0:
        return (rng.random((n_rep, length)) < p).astype(np.int8)
    ab = 1 / rho - 1
    a, b = p * ab, (1 - p) * ab
    n_blocks = int(np.ceil(length / day_size)) + 1
    rates = rng.beta(a, b, (n_rep, n_blocks))
    idx = (np.arange(length) // day_size).astype(int)
    return (rng.random((n_rep, length)) < rates[:, idx]).astype(np.int8)


def cusum_matrix(Y: np.ndarray, p0: float, p1: float) -> np.ndarray:
    a, b = np.log(p1 / p0), np.log((1 - p1) / (1 - p0))
    inc = np.where(Y == 1, a, b)
    S = np.empty(Y.shape)
    acc = np.zeros(Y.shape[0])
    for t in range(Y.shape[1]):
        acc = np.maximum(0.0, acc + inc[:, t])
        S[:, t] = acc
    return S


def ewma_matrix(Y: np.ndarray, p0: float, lam: float) -> np.ndarray:
    Z = np.empty(Y.shape)
    acc = np.full(Y.shape[0], p0)
    for t in range(Y.shape[1]):
        acc = lam * Y[:, t] + (1 - lam) * acc
        Z[:, t] = acc
    return Z


def arl(stat: str, p_true: float, p0: float, p1: float, h: float, lam: float = 0.05, n_rep: int = 2000,
        length: int = 20000, rho: float = 0.0, seed: int = 0) -> dict:
    """Average run length (entities until the first signal) by simulation, with its standard error.
    Runs that do not signal within `length` are censored at `length` (reported as the share censored)."""
    rng = np.random.default_rng(seed)
    Y = _sim_bernoulli(p_true, n_rep, length, rng, rho)
    paths = cusum_matrix(Y, p0, p1) if stat == "cusum" else ewma_matrix(Y, p0, lam)
    rl = _first_cross(paths, h)
    censored = float(np.mean(~(paths >= h).any(1)))
    return {"arl": float(rl.mean()), "se": float(rl.std(ddof=1) / np.sqrt(n_rep)), "median": float(np.median(rl)),
            "censored": censored}


def calibrate(stat: str, p0: float, p1: float, target: float, lam: float = 0.05, lo: float = 0.5, hi: float = 10.0,
              n_rep: int = 2000, seed: int = 0, iters: int = 18) -> float:
    """Threshold h giving an in-control ARL close to `target` (bisection on simulated ARL with common random numbers)."""
    rng = np.random.default_rng(seed)
    length = int(target * 8)
    Y = _sim_bernoulli(p0, n_rep, length, rng)
    paths = cusum_matrix(Y, p0, p1) if stat == "cusum" else ewma_matrix(Y, p0, lam)
    for _ in range(iters):
        mid = (lo + hi) / 2
        if _first_cross(paths, mid).mean() < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def shewhart_daily_arl(p_true: float, pbar: float, day_sizes: np.ndarray, n_rep: int = 4000, seed: int = 0,
                       max_days: int = 4000, rho: float = 0.0, k: float = 3.0) -> dict:
    """Entities until the first day above the p chart's UCL (k sigma), with day sizes resampled from the real ones."""
    rng = np.random.default_rng(seed)
    sizes = rng.choice(day_sizes, (n_rep, max_days))
    if rho > 0:
        ab = 1 / rho - 1
        rates = rng.beta(p_true * ab, (1 - p_true) * ab, (n_rep, max_days))
    else:
        rates = np.full((n_rep, max_days), p_true)
    d = rng.binomial(sizes, rates)
    ucl = pbar + k * np.sqrt(pbar * (1 - pbar) / sizes)
    hit = d / sizes > ucl
    first = np.where(hit.any(1), hit.argmax(1), max_days - 1)
    ent = np.array([sizes[i, :first[i] + 1].sum() for i in range(n_rep)])
    return {"arl": float(ent.mean()), "se": float(ent.std(ddof=1) / np.sqrt(n_rep)), "censored": float(np.mean(~hit.any(1)))}


def segment_bernoulli(y: np.ndarray, penalty: float | None = None, min_size: int = 30) -> list[int]:
    """Optimal partition of a 0/1 sequence into segments of constant rate (dynamic programming on the binomial
    log-likelihood), with a BIC penalty of ln(n) per extra segment by default. Returns the segment start indices."""
    y = np.asarray(y, float)
    n = len(y)
    pen = np.log(n) if penalty is None else penalty
    cs = np.concatenate([[0.0], np.cumsum(y)])

    def seg_ll(i, j):  # segments [i, j) for vector j
        k = cs[j] - cs[i]
        m = j - i
        p = np.clip(k / m, 1e-12, 1 - 1e-12)
        return np.where((k == 0) | (k == m), 0.0, k * np.log(p) + (m - k) * np.log(1 - p))

    F = np.full(n + 1, -np.inf)
    F[0] = 0.0
    back = np.zeros(n + 1, int)
    for j in range(min_size, n + 1):
        i = np.arange(0, j - min_size + 1)
        ok = (i == 0) | (i >= min_size)
        i = i[ok]
        val = F[i] + seg_ll(i, np.full(len(i), j)) - pen
        k = int(np.argmax(val))
        F[j], back[j] = val[k], i[k]
    starts, j = [], n
    while j > 0:
        starts.append(int(back[j]))
        j = back[j]
    return sorted(starts)


def signals(path: np.ndarray, h: float) -> list[int]:
    """Indices where a CUSUM path crosses h, restarting from zero after each signal (path recomputed by caller)."""
    return [int(t) for t in np.where(path >= h)[0]]


def cusum_with_restart(y: np.ndarray, p0: float, p1: float, h: float) -> tuple[np.ndarray, list[int]]:
    a, b = np.log(p1 / p0), np.log((1 - p1) / (1 - p0))
    s = np.empty(len(y))
    acc, sig = 0.0, []
    for t, v in enumerate(y):
        acc = max(0.0, acc + (a if v else b))
        s[t] = acc
        if acc >= h:
            sig.append(t)
            acc = 0.0
    return s, sig


def calibrate_shewhart(p0: float, day_sizes: np.ndarray, target: float, lo: float = 1.0, hi: float = 4.0,
                       n_rep: int = 2000, seed: int = 0, iters: int = 14) -> float:
    """Sigma multiple k for the daily p chart giving an in-control ARL close to `target` (common random numbers)."""
    for _ in range(iters):
        mid = (lo + hi) / 2
        if shewhart_daily_arl(p0, p0, day_sizes, n_rep=n_rep, seed=seed, max_days=1500, k=mid)["arl"] < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
