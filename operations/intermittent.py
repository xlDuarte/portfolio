"""Intermittent demand (#002): classification, forecasting and order-up-to levels.

Classes (Syntetos, Boylan & Croston, 2005): ADI = periods / periods with demand, CV² of the non-zero sizes;
cut-offs ADI 1.32 and CV² 0.49 → smooth, erratic, intermittent, lumpy.

Methods, all vectorised over series (rows) and stepping through time (columns):
  SES      f ← f + α (y − f)
  Croston  on a demand: z ← z + α (y − z), p ← p + α (q − p), q = periods since the previous demand; f = z / p
  SBA      Croston × (1 − α/2)  (Syntetos & Boylan, 2005: removes Croston's positive bias)
  TSB      z as Croston on demands; every period d ← d + β (1[y > 0] − d); f = d · z  (Teunter, Syntetos & Babai, 2011)

Order-up-to with review R = 1 and lead time L (backorders): with the inventory position raised to S every period, the
net stock at the end of period t is S − (D_{t−L} + … + D_t). The level S for a cycle-service target p is the p-quantile
of demand over L + 1 periods, under a normal, a negative-binomial or an empirical (overlapping training sums) model.
"""
from __future__ import annotations

import numpy as np
from scipy import stats

ADI_CUT, CV2_CUT = 1.32, 0.49


def sbc_class(y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """ADI, CV² and class label per row of y (parts × periods); rows need at least one demand."""
    y = np.asarray(y, float)
    pos = y > 0
    n = pos.sum(1)
    if (n == 0).any():
        raise ValueError("every series needs at least one demand")
    adi = y.shape[1] / n
    s = np.where(pos, y, np.nan)
    m = np.nanmean(s, 1)
    cv2 = np.nanvar(s, 1) / m ** 2
    lab = np.where(adi < ADI_CUT, np.where(cv2 < CV2_CUT, "smooth", "erratic"),
                   np.where(cv2 < CV2_CUT, "intermittent", "lumpy"))
    return adi, cv2, lab


def _croston_states(y, alpha):
    """One-step-ahead Croston ratio z/p for every period (forecast made before seeing y_t), and the final one."""
    y = np.asarray(y, float)
    k, T = y.shape
    first = np.argmax(y > 0, 1)                            # index of the first demand
    z = y[np.arange(k), first].copy()
    p = first + 1.0
    q = np.zeros(k)
    out = np.full((k, T), np.nan)
    for t in range(T):
        started = t > first
        out[:, t] = np.where(started, z / p, np.nan)
        q += 1
        hit = (y[:, t] > 0) & started
        z = np.where(hit, z + alpha * (y[:, t] - z), z)
        p = np.where(hit, p + alpha * (q - p), p)
        q = np.where(y[:, t] > 0, 0, q)
    return out, z / p


def forecasts(y: np.ndarray, alpha: float = 0.1, beta: float = 0.1, warm: int = 12) -> dict[str, dict]:
    """For each method: one-step-ahead in-sample forecasts ("fit") and the forecast from the last origin ("next").

    SES starts at the mean of the first `warm` periods; TSB at the first demand size and the demand rate of the
    first `warm` periods. In-sample errors are read after `warm` periods.
    """
    y = np.asarray(y, float)
    k, T = y.shape
    res = {}
    f = y[:, :warm].mean(1)
    fit = np.full((k, T), np.nan)
    for t in range(T):
        fit[:, t] = f
        f = f + alpha * (y[:, t] - f)
    res["SES"] = {"fit": fit, "next": f}
    c_fit, c_next = _croston_states(y, alpha)
    res["Croston"] = {"fit": c_fit, "next": c_next}
    res["SBA"] = {"fit": c_fit * (1 - alpha / 2), "next": c_next * (1 - alpha / 2)}
    first = np.argmax(y > 0, 1)
    z = y[np.arange(k), first].copy()
    d = (y[:, :warm] > 0).mean(1)
    fit = np.full((k, T), np.nan)
    for t in range(T):
        fit[:, t] = d * z
        hit = y[:, t] > 0
        z = np.where(hit, z + alpha * (y[:, t] - z), z)
        d = d + beta * (hit - d)
    res["TSB"] = {"fit": fit, "next": d * z}
    res["Zero"] = {"fit": np.zeros((k, T)), "next": np.zeros(k)}
    for v in res.values():
        e = y[:, warm:] - v["fit"][:, warm:]
        v["rmse"] = np.sqrt(np.nanmean(e ** 2, 1))
    return res


def accuracy(test: np.ndarray, train: np.ndarray, fc: np.ndarray) -> dict[str, float]:
    """Flat forecast fc (one per series) against the test months; errors scaled by each series' training mean.

    sMAE = mean|e| / ȳ, sME = mean(e) / ȳ (positive: forecast too low), sMSE = mean(e²) / ȳ² (Kourentzes, 2014),
    all averaged over series. Means: these scaled errors stay defined when the test months are all zero.
    """
    ybar = train.mean(1)
    e = test - fc[:, None]
    return {"sMAE": float(np.mean(np.abs(e).mean(1) / ybar)), "sME": float(np.mean(e.mean(1) / ybar)),
            "sMSE": float(np.mean((e ** 2).mean(1) / ybar ** 2))}


# ------------------------------------------------------------------------------------------------ levels
def level_normal(f, rmse, p, L=1):
    """S = ⌈(L+1) f + z_p √(L+1) σ⌉, σ = one-step RMSE (the textbook formula); never below 0."""
    n = L + 1
    return np.maximum(0, np.ceil(n * f + stats.norm.ppf(p) * np.sqrt(n) * rmse - 1e-9))


def nbinom_params(mean, var):
    """(r, p) of the negative binomial with this mean and variance (variance kept above the mean)."""
    mean = np.maximum(mean, 1e-9)
    var = np.maximum(var, mean * (1 + 1e-6))
    r = mean ** 2 / (var - mean)
    return r, r / (r + mean)


def level_nbinom(f, rmse, p, L=1):
    """S = p-quantile of a negative binomial with mean (L+1) f and variance (L+1) σ² (at least the mean)."""
    n = L + 1
    r, q = nbinom_params(n * f, n * rmse ** 2)
    return np.where(f > 0, stats.nbinom.ppf(p, r, q), 0.0)


def level_empirical(train, p, L=1, warm=12):
    """S = p-quantile (higher order statistic) of the overlapping (L+1)-period sums of the training months after warm-up."""
    n = L + 1
    y = np.asarray(train, float)[:, warm:]
    sums = np.lib.stride_tricks.sliding_window_view(y, n, axis=1).sum(-1)
    return np.quantile(sums, p, axis=1, method="higher")


def evaluate_levels(S, test, last_train, L=1):
    """Order-up-to S (one per series) against the real test demand.

    Cycle service = share of series-months whose net stock ends ≥ 0; fill rate = demand served from stock / demand,
    pooled; on-hand = mean end-of-month stock per series. The L months before the first test month come from training.
    """
    S = np.asarray(S, float)[:, None]
    d = np.concatenate([np.asarray(last_train, float).reshape(len(S), -1)[:, -L:], test], 1)
    win = np.lib.stride_tricks.sliding_window_view(d, L + 1, axis=1).sum(-1)          # D_{t−L} … D_t
    net_end = S - win
    start = S - (win - test)                                                           # stock before this month's demand
    served = np.minimum(test, np.maximum(start, 0))
    return {"csl": float((net_end >= 0).mean()), "fill": float(served.sum() / test.sum()),
            "on_hand": float(np.maximum(net_end, 0).mean(1).mean()), "S_mean": float(S.mean())}
