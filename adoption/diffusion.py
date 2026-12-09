"""Diffusion curves for the share of electric cars in new sales (#011).

s(t) is the EV share of new-car sales (fraction). Models, all fitted by least squares on log s (shares span three
orders of magnitude, so errors are roughly multiplicative):
- logistic with ceiling 1: logit s = k (t − t0), two parameters;
- logistic with free ceiling m: s = m / (1 + e^{−k (t − t0)});
- Bass with free ceiling m: s = m (1 − e^{−(p+q) τ}) / (1 + (q/p) e^{−(p+q) τ}), τ = years since 2009;
- naive benchmarks: last value, and drift on the logit scale (last logit + mean change of the last 3 years).
Prediction intervals by residual bootstrap on the log scale (refit on each resample).
"""
from __future__ import annotations

import warnings

import numpy as np
from scipy import optimize

T0 = 2009.0
MODELS = ("logística (teto 100 %)", "logística (teto livre)", "Bass (teto livre)", "último valor", "deriva no logit")


def logit(s):
    return np.log(s / (1 - s))


def f_logistic(t, k, t0, m=1.0):
    return m / (1 + np.exp(-k * (t - t0)))


def f_bass(t, p, q, m):
    tau = np.clip(t - T0, 1e-9, None)
    e = np.exp(-(p + q) * tau)
    return m * (1 - e) / (1 + (q / p) * e)


def _fit(model: str, t, s):
    t, s = np.asarray(t, float), np.asarray(s, float)
    ls = np.log(s)
    smax = s.max()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if model == "logística (teto 100 %)":
            k, b = np.polyfit(t, logit(s), 1)
            return (k, -b / k)
        if model == "logística (teto livre)":
            k0, b0 = np.polyfit(t, logit(s), 1)
            r = optimize.least_squares(lambda th: np.log(f_logistic(t, th[0], th[1], th[2])) - ls,
                                       x0=[max(k0, 0.05), -b0 / k0 if k0 > 0 else t.mean(), max(min(1.0, 2 * smax), smax * 1.01)],
                                       bounds=([1e-3, 1990, smax], [5, 2100, 1.0]))
            return tuple(r.x)
        if model == "Bass (teto livre)":
            r = optimize.least_squares(lambda th: np.log(f_bass(t, th[0], th[1], th[2])) - ls,
                                       x0=[1e-4, 0.5, max(min(1.0, 2 * smax), smax * 1.01)],
                                       bounds=([1e-8, 1e-3, smax], [0.5, 5, 1.0]), x_scale=[1e-4, 0.1, 0.1])
            return tuple(r.x)
    raise ValueError(model)


def _predict(model: str, theta, t):
    if model == "logística (teto 100 %)":
        return f_logistic(t, theta[0], theta[1])
    if model == "logística (teto livre)":
        return f_logistic(t, *theta)
    return f_bass(t, *theta)


def forecast(model: str, t, s, t_new) -> np.ndarray:
    t, s, t_new = np.asarray(t, float), np.asarray(s, float), np.asarray(t_new, float)
    if model == "último valor":
        return np.full(len(t_new), s[-1])
    if model == "deriva no logit":
        lg = logit(s)
        d = np.mean(np.diff(lg[-4:]))
        return 1 / (1 + np.exp(-(lg[-1] + d * (t_new - t[-1]))))
    return _predict(model, _fit(model, t, s), t_new)


def fit(model: str, t, s):
    return _fit(model, t, s)


def bootstrap(model: str, t, s, t_new, n_boot: int = 200, seed: int = 0) -> dict:
    """Residual bootstrap on log s: refit on fitted × exp(resampled residual); also returns the ceiling draws."""
    t, s = np.asarray(t, float), np.asarray(s, float)
    th = _fit(model, t, s)
    fitted = _predict(model, th, t)
    res = np.log(s) - np.log(fitted)
    rng = np.random.default_rng(seed)
    paths, ceil = [], []
    for _ in range(n_boot):
        sb = np.clip(fitted * np.exp(rng.choice(res, len(res))), 1e-6, 0.999)
        try:
            tb = _fit(model, t, sb)
        except Exception:  # noqa: BLE001 — a failed refit is dropped, and counted
            continue
        draw = _predict(model, tb, np.asarray(t_new, float)) * np.exp(rng.choice(res, len(t_new)))
        paths.append(np.clip(draw, 0, 1))
        ceil.append(tb[2] if len(tb) == 3 else 1.0)
    paths = np.array(paths)
    return {"theta": th, "mid": _predict(model, th, np.asarray(t_new, float)),
            "lo": np.percentile(paths, 10, axis=0), "hi": np.percentile(paths, 90, axis=0),
            "ceil": np.array(ceil), "n_ok": len(paths)}
