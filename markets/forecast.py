"""Probabilistic forecasts of monthly prices and indices with a rolling origin (#061; reused in phase 8b).

Every model forecasts log(y) h months ahead as a Gaussian (mean, sd); scores are computed on the log scale, so a CRPS
of 0.05 means about 5 % of the level.
- random walk: mean = last value, sd = σ√h with σ the sd of monthly log changes in the window.
- random walk with drift: adds h × the mean monthly change.
- Holt-Winters (additive trend and season), the project's original method, as a state-space ETS(A,A,A) so that it
  has prediction intervals.
- damped trend ETS(A,Ad,N).
- ARIMA(1,1,0): monthly changes with first-order autocorrelation (momentum).
Scores: CRPS of the Gaussian predictive (Gneiting and Raftery, 2007), coverage of the 80 % and 95 % intervals, and
the absolute error of the mean.
"""
from __future__ import annotations

import warnings

import numpy as np
from scipy import stats

from markets.risk import crps_normal

MODELS = ("passeio aleatório", "passeio com deriva", "Holt-Winters", "ETS amortecido", "ARIMA(1,1,0)")


def _rw(y, h, drift):
    d = np.diff(y)
    mu = y[-1] + (d.mean() * h if drift else 0.0)
    return mu, d.std(ddof=1) * np.sqrt(h)


def _sm(model: str, y: np.ndarray, hmax: int):
    """Mean and sd for horizons 1..hmax from statsmodels."""
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel
    import pandas as pd
    y = pd.Series(np.asarray(y, float))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if model == "ARIMA(1,1,0)":
            res = ARIMA(y, order=(1, 1, 0), trend="n").fit()
            f = res.get_forecast(hmax)
            return np.asarray(f.predicted_mean), np.sqrt(np.asarray(f.var_pred_mean))
        if model == "Holt-Winters":
            m = ETSModel(y, error="add", trend="add", seasonal="add", seasonal_periods=12)
        else:
            m = ETSModel(y, error="add", trend="add", damped_trend=True)
        res = m.fit(disp=False, maxiter=200)
        f = res.get_prediction(start=len(y), end=len(y) + hmax - 1)
        sf = f.summary_frame(alpha=0.2)
        mean = np.asarray(sf["mean"])
        sd = (np.asarray(sf["pi_upper"]) - np.asarray(sf["pi_lower"])) / (2 * stats.norm.ppf(0.9))
        return mean, sd


def rolling(y: np.ndarray, origins, horizons=(1, 3, 6, 12), window: int | None = 360) -> dict:
    """Forecasts of log y from each origin index t (data up to and including t). Returns per model and horizon
    the arrays of mean, sd and the realised value."""
    ly = np.log(np.asarray(y, float))
    hmax = max(horizons)
    out = {m: {h: {"mu": [], "sd": [], "y": [], "t": []} for h in horizons} for m in MODELS}
    for t in origins:
        if t + hmax >= len(ly):
            continue
        hist = ly[max(0, t + 1 - window) if window else 0:t + 1]
        preds = {}
        for m in MODELS:
            if m == "passeio aleatório":
                preds[m] = [_rw(hist, h, False) for h in range(1, hmax + 1)]
            elif m == "passeio com deriva":
                preds[m] = [_rw(hist, h, True) for h in range(1, hmax + 1)]
            else:
                mu, sd = _sm(m, hist, hmax)
                preds[m] = list(zip(mu, sd))
        for m in MODELS:
            for h in horizons:
                mu, sd = preds[m][h - 1]
                o = out[m][h]
                o["mu"].append(mu)
                o["sd"].append(sd)
                o["y"].append(ly[t + h])
                o["t"].append(t)
    for m in MODELS:
        for h in horizons:
            for k in out[m][h]:
                out[m][h][k] = np.asarray(out[m][h][k])
    return out


def scores(o: dict) -> dict:
    mu, sd, y = o["mu"], o["sd"], o["y"]
    z = (y - mu) / sd
    return {"crps": float(np.mean(crps_normal(y, mu, sd))), "mae": float(np.mean(np.abs(y - mu))),
            "cov80": float(np.mean(np.abs(z) <= stats.norm.ppf(0.9))),
            "cov95": float(np.mean(np.abs(z) <= stats.norm.ppf(0.975))), "n": int(len(y))}


def boot_diff(a: np.ndarray, b: np.ndarray, block: int = 12, n: int = 2000, seed: int = 0) -> list[float]:
    """95 % interval of mean(b − a) by moving-block bootstrap (blocks of `block` origins, for overlapping horizons)."""
    rng = np.random.default_rng(seed)
    d = np.asarray(b) - np.asarray(a)
    k = int(np.ceil(len(d) / block))
    starts = rng.integers(0, len(d) - block + 1, (n, k))
    idx = (starts[..., None] + np.arange(block)).reshape(n, -1)[:, :len(d)]
    v = d[idx].mean(1)
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
