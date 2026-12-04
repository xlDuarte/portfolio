"""Lead-time distributions and SLA quantiles (#019).

Candidates fitted by maximum likelihood with location 0: lognormal, gamma, Weibull; compared by AIC. Empirical
quantiles carry a distribution-free confidence interval from the binomial distribution of order statistics (the
number of observations below the true q-quantile is Binomial(n, q)). Orders shipped but not yet delivered when the
data stop are right-censored; the Kaplan–Meier quantile includes them, and the gap to the delivered-only quantile
measures that bias.
"""
from __future__ import annotations

import numpy as np
from scipy import stats

DISTS = {"lognormal": stats.lognorm, "gamma": stats.gamma, "Weibull": stats.weibull_min}
REGION = {**dict.fromkeys(["AC", "AP", "AM", "PA", "RO", "RR", "TO"], "Norte"),
          **dict.fromkeys(["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"], "Nordeste"),
          **dict.fromkeys(["DF", "GO", "MT", "MS"], "Centro-Oeste"),
          **dict.fromkeys(["ES", "MG", "RJ", "SP"], "Sudeste"),
          **dict.fromkeys(["PR", "RS", "SC"], "Sul")}


def fit(x: np.ndarray, qs=(0.5, 0.9, 0.95)) -> dict:
    """ML fit of each candidate (location fixed at 0); AIC, BIC and quantiles."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x) & (x > 0)]
    n = len(x)
    out = {}
    for name, d in DISTS.items():
        par = d.fit(x, floc=0)
        ll = float(d.logpdf(x, *par).sum())
        out[name] = {"params": [float(v) for v in par], "loglik": ll, "aic": 4 - 2 * ll, "bic": 2 * np.log(n) - 2 * ll,
                     "q": {str(q): float(d.ppf(q, *par)) for q in qs}}
    best = min(out, key=lambda k: out[k]["aic"])
    for v in out.values():
        v["d_aic"] = v["aic"] - out[best]["aic"]
    return {"n": n, "best": best, "models": out}


def quantile_ci(x: np.ndarray, q: float, level: float = 0.95) -> tuple[float, float, float]:
    """Empirical q-quantile and its distribution-free CI from order statistics."""
    x = np.sort(np.asarray(x, float)[np.isfinite(x)])
    n = len(x)
    a = (1 - level) / 2
    lo = int(stats.binom.ppf(a, n, q)) - 1
    hi = int(stats.binom.ppf(1 - a, n, q))
    est = float(np.quantile(x, q, method="higher"))
    return est, float(x[max(lo, 0)]), float(x[min(hi, n - 1)])


def km_quantile(t: np.ndarray, event: np.ndarray, q: float) -> float:
    """Kaplan–Meier q-quantile: smallest time with estimated F(t) ≥ q (event = 1 delivered, 0 censored)."""
    t = np.asarray(t, float); e = np.asarray(event, bool)
    order = np.argsort(t, kind="stable")
    t, e = t[order], e[order]
    uniq, idx = np.unique(t, return_index=True)
    at_risk = len(t) - idx
    d = np.add.reduceat(e.astype(int), idx)
    S = np.cumprod(1 - d / at_risk)
    hit = np.flatnonzero(1 - S >= q)
    return float(uniq[hit[0]]) if len(hit) else float("nan")


def coverage(sla: float, x: np.ndarray) -> float:
    """Share of later lead times at or under an SLA set earlier."""
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return float((x <= sla).mean())


def ecdf_points(x: np.ndarray, grid: np.ndarray) -> list[float]:
    x = np.sort(np.asarray(x, float)[np.isfinite(x)])
    return (np.searchsorted(x, grid, side="right") / len(x)).tolist()
