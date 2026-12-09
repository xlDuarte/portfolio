"""Monthly volume forecasts with state-space models and a leading indicator (#027).

Target: log of an industrial-production index (durable materials, IPDMAT) as a public proxy for forged-parts volume.
Every model returns a Gaussian forecast of the log level h months ahead (mean, sd), scored with CRPS.

Models
- random walk: last value, sd = σ√h.
- local level (Kalman filter, statsmodels UnobservedComponents): random walk observed with noise.
- local linear trend: level and slope both random walks.
- AR(2) on monthly log changes (univariate benchmark for the VAR).
- VAR(2) on monthly log changes of production and of new durable-goods orders: tests whether orders lead
  production. Cumulated forecasts and their variance come from the VAR's moving-average weights.
A level-plus-AR(1)-cycle variant was tried and dropped: on this index its cycle and irregular variances are estimated
at zero, so it reduces to the local level, which itself reduces to the random walk (no measurement noise).
The UC models are refitted every `refit` origins; between refits the stored parameters are re-filtered on the
moving window (same likelihood, no re-optimisation).
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

UC_SPECS = {"nível local": dict(level="llevel"),
            "tendência local": dict(level="lltrend")}
MODELS = ("passeio aleatório", *UC_SPECS, "AR(2) nas variações", "VAR(2) com encomendas")


def _uc(spec: dict, y: np.ndarray, params=None):
    from statsmodels.tsa.statespace.structural import UnobservedComponents
    mod = UnobservedComponents(pd.Series(y), **spec)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if params is None:
            res = mod.fit(disp=False, maxiter=500)
        else:
            res = mod.filter(params)
    return res


def uc_forecast(res, hmax: int) -> tuple[np.ndarray, np.ndarray]:
    f = res.get_forecast(hmax)
    return np.asarray(f.predicted_mean), np.sqrt(np.asarray(f.var_pred_mean))


def var_cum_forecast(D: np.ndarray, p: int, hmax: int, target: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """VAR(p) with constant on the rows of D (T × k changes). Mean and sd of the cumulated change of column `target`
    over 1..hmax steps. Var(Σ_{j=1}^h e_{T+j}) = Σ_{j=1}^h S_{h−j} Σ S_{h−j}', with S_m = Σ_{i=0}^m Φ_i."""
    from statsmodels.tsa.api import VAR
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = VAR(D).fit(p, trend="c")
    fc = res.forecast(D[-p:], hmax)
    mean = np.cumsum(fc[:, target])
    Phi = res.ma_rep(hmax)  # Φ_0 = I … Φ_hmax
    S = np.cumsum(Phi, axis=0)
    sig = res.sigma_u
    sd = np.empty(hmax)
    for h in range(1, hmax + 1):
        v = sum(S[h - j] @ sig @ S[h - j].T for j in range(1, h + 1))
        sd[h - 1] = np.sqrt(v[target, target])
    return mean, sd


def ar_cum_forecast(d: np.ndarray, p: int, hmax: int):
    """AR(p) with constant by OLS; cumulated forecast mean and sd from the MA weights."""
    X = np.column_stack([np.ones(len(d) - p)] + [d[p - i - 1:len(d) - i - 1] for i in range(p)])
    yv = d[p:]
    beta, *_ = np.linalg.lstsq(X, yv, rcond=None)
    resid = yv - X @ beta
    s2 = resid @ resid / (len(yv) - X.shape[1])
    c, phi = beta[0], beta[1:]
    hist = list(d[-p:])
    fc = []
    for _ in range(hmax):
        nxt = c + sum(phi[i] * hist[-1 - i] for i in range(p))
        fc.append(nxt)
        hist.append(nxt)
    psi = np.zeros(hmax + 1)
    psi[0] = 1.0
    for j in range(1, hmax + 1):
        psi[j] = sum(phi[i] * psi[j - 1 - i] for i in range(min(p, j)))
    S = np.cumsum(psi)
    sd = np.array([np.sqrt(s2 * sum(S[h - j] ** 2 for j in range(1, h + 1))) for h in range(1, hmax + 1)])
    return np.cumsum(fc), sd


def rolling(y: np.ndarray, x: np.ndarray, origins, horizons=(1, 3, 6, 12), window: int = 360, refit: int = 12,
            p: int = 2) -> dict:
    """Forecasts of log y from each origin t (data up to t). x is the leading indicator (same index)."""
    ly, lx = np.log(np.asarray(y, float)), np.log(np.asarray(x, float))
    hmax = max(horizons)
    out = {m: {h: {"mu": [], "sd": [], "y": [], "t": []} for h in horizons} for m in MODELS}
    params = {}
    for k, t in enumerate(origins):
        if t + hmax >= len(ly):
            continue
        lo = max(0, t + 1 - window)
        hy, hx = ly[lo:t + 1], lx[lo:t + 1]
        preds = {}
        d = np.diff(hy)
        sig = d.std(ddof=1)
        preds["passeio aleatório"] = (np.full(hmax, hy[-1]), sig * np.sqrt(np.arange(1, hmax + 1)))
        for name, spec in UC_SPECS.items():
            if k % refit == 0 or name not in params:
                res = _uc(spec, hy)
                params[name] = res.params
            else:
                res = _uc(spec, hy, params[name])
            preds[name] = uc_forecast(res, hmax)
        m, s = ar_cum_forecast(d, p, hmax)
        preds["AR(2) nas variações"] = (hy[-1] + m, s)
        m, s = var_cum_forecast(np.column_stack([d, np.diff(hx)]), p, hmax)
        preds["VAR(2) com encomendas"] = (hy[-1] + m, s)
        for name in MODELS:
            mu, sd = preds[name]
            for h in horizons:
                o = out[name][h]
                o["mu"].append(float(mu[h - 1]))
                o["sd"].append(float(sd[h - 1]))
                o["y"].append(float(ly[t + h]))
                o["t"].append(t)
    for name in MODELS:
        for h in horizons:
            for key in out[name][h]:
                out[name][h][key] = np.asarray(out[name][h][key])
    return out


def cross_correlation(a: np.ndarray, b: np.ndarray, max_lag: int = 12) -> dict:
    """corr(a_t, b_{t−k}) for k = 0..max_lag (b leading a when the peak is at k > 0)."""
    out = {}
    for k in range(max_lag + 1):
        x, z = (a[k:], b[:len(b) - k]) if k else (a, b)
        out[k] = float(np.corrcoef(x, z)[0, 1])
    return out
