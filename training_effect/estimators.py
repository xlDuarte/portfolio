"""Does training work, and can you tell without an experiment? (project #001)

The National Supported Work Demonstration randomly assigned disadvantaged workers to a year of supported work with
on-the-job training. In the Dehejia-Wahba subsample (185 trained, 260 randomized controls) the experiment gives the
benchmark effect on 1978 earnings. LaLonde (1986) then threw the experimental controls away and asked whether the usual
non-experimental methods, with comparison groups from two national surveys (CPS and PSID), would recover it.

Everything here estimates the effect on the trained (ATT): the experimental difference in means; ordinary least squares
with covariates; and four propensity-score designs (stratification, inverse-probability weighting, nearest-neighbour
matching and the doubly robust AIPW estimator), each with and without trimming the comparison group to the region of
overlap with the trained.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

COVARIATES = ["age", "education", "black", "hispanic", "married", "nodegree", "re74", "re75"]
OUTCOME = "re78"


def features(d: pd.DataFrame, drop: tuple = ()) -> pd.DataFrame:
    """Dehejia-Wahba style propensity terms: squares, zero-earnings indicators and one interaction. Covariates in
    `drop` are left out with the terms built from them (used by the placebo test and by LaLonde's sample, which has no
    1974 earnings)."""
    cov = [c for c in COVARIATES if c not in drop]
    x = d[cov].astype(float).copy()
    x["age2"] = x["age"] ** 2
    x["education2"] = x["education"] ** 2
    for yr in ("re74", "re75"):
        if yr in cov:
            x[f"u{yr[2:]}"] = (x[yr] == 0).astype(float)
            x[yr] /= 1000.0
    if "re74" in cov:
        x["educ_re74"] = x["education"] * x["re74"]
    return x


def combine(treated: pd.DataFrame, controls: pd.DataFrame) -> pd.DataFrame:
    t = treated.assign(treat=1)
    c = controls.assign(treat=0)
    return pd.concat([t, c], ignore_index=True)


def propensity(d: pd.DataFrame, drop: tuple = ()) -> np.ndarray:
    X = features(d, drop).values
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    m = LogisticRegression(C=1e6, max_iter=5000).fit((X - mu) / sd, d["treat"].values)
    return np.clip(m.predict_proba((X - mu) / sd)[:, 1], 1e-6, 1 - 1e-6)


def trim_to_overlap(d: pd.DataFrame, ps: np.ndarray) -> np.ndarray:
    """Keep every trained unit and the comparison units inside the trained units' propensity range."""
    t = d["treat"].values == 1
    lo, hi = ps[t].min(), ps[t].max()
    return t | ((ps >= lo) & (ps <= hi))


def diff_means(d: pd.DataFrame, outcome: str = OUTCOME) -> float:
    t = d["treat"].values == 1
    y = d[outcome].values
    return float(y[t].mean() - y[~t].mean())


def ols(d: pd.DataFrame, outcome: str = OUTCOME, drop: tuple = ()) -> float:
    X = np.column_stack([np.ones(len(d)), d["treat"].values, features(d, drop).values])
    beta, *_ = np.linalg.lstsq(X, d[outcome].values, rcond=None)
    return float(beta[1])


def ipw_att(d: pd.DataFrame, ps: np.ndarray, outcome: str = OUTCOME) -> float:
    """Normalized (Hajek) ATT weights: controls weighted by e/(1-e)."""
    t = d["treat"].values == 1
    y = d[outcome].values
    w = ps[~t] / (1 - ps[~t])
    return float(y[t].mean() - np.sum(w * y[~t]) / np.sum(w))


def aipw_att(d: pd.DataFrame, ps: np.ndarray, outcome: str = OUTCOME, drop: tuple = ()) -> float:
    """Doubly robust ATT: outcome regression on the controls, corrected by the weighted control residuals."""
    t = d["treat"].values == 1
    y = d[outcome].values
    X = np.column_stack([np.ones(len(d)), features(d, drop).values])
    beta, *_ = np.linalg.lstsq(X[~t], y[~t], rcond=None)
    m0 = X @ beta
    w = ps[~t] / (1 - ps[~t])
    return float(np.mean(y[t] - m0[t]) - np.sum(w * (y[~t] - m0[~t])) / np.sum(w))


def stratified_att(d: pd.DataFrame, ps: np.ndarray, n_strata: int = 5, outcome: str = OUTCOME) -> float:
    """Strata by quantiles of the treated propensity scores; strata without controls are dropped."""
    t = d["treat"].values == 1
    y = d[outcome].values
    edges = np.quantile(ps[t], np.linspace(0, 1, n_strata + 1))
    edges[0], edges[-1] = -np.inf, np.inf
    s = np.digitize(ps, edges[1:-1])
    effects, weights = [], []
    for k in range(n_strata):
        tk, ck = t & (s == k), ~t & (s == k)
        if tk.sum() and ck.sum():
            effects.append(y[tk].mean() - y[ck].mean())
            weights.append(tk.sum())
    return float(np.average(effects, weights=weights))


def match_att(d: pd.DataFrame, ps: np.ndarray, outcome: str = OUTCOME) -> float:
    """One-to-one nearest neighbour on the logit of the score, with replacement."""
    t = d["treat"].values == 1
    y = d[outcome].values
    lc = np.log(ps[~t] / (1 - ps[~t]))
    order = np.argsort(lc)
    lc_sorted, yc = lc[order], y[~t][order]
    lt = np.log(ps[t] / (1 - ps[t]))
    i = np.clip(np.searchsorted(lc_sorted, lt), 1, len(lc_sorted) - 1)
    left_closer = np.abs(lt - lc_sorted[i - 1]) <= np.abs(lc_sorted[i] - lt)
    j = np.where(left_closer, i - 1, i)
    return float(np.mean(y[t] - yc[j]))


def smd(d: pd.DataFrame, weights: np.ndarray | None = None) -> dict:
    """Standardized mean differences (pooled sd of the unweighted groups) for the covariates and zero earnings."""
    t = d["treat"].values == 1
    x = d[COVARIATES].astype(float).assign(u74=(d["re74"] == 0).astype(float), u75=(d["re75"] == 0).astype(float))
    w = np.ones(len(d)) if weights is None else weights
    out = {}
    for c in x:
        v = x[c].values
        mt = v[t].mean()
        mc = np.average(v[~t], weights=w[~t])
        sd = np.sqrt((v[t].var(ddof=1) + v[~t].var(ddof=1)) / 2)
        out[c] = float((mt - mc) / sd) if sd > 0 else 0.0
    return out


def ess(weights: np.ndarray) -> float:
    """Kish effective sample size."""
    w = np.asarray(weights, float)
    return float(w.sum() ** 2 / np.sum(w ** 2))


ESTIMATORS = ("diff", "ols", "strata", "ipw", "match", "aipw")


def estimate_all(d: pd.DataFrame, trim: bool, outcome: str = OUTCOME, drop: tuple = (), n_strata: int = 5
                 ) -> tuple[dict, dict]:
    """All six estimates on one combined sample; the propensity model is refitted on the trimmed sample."""
    ps = propensity(d, drop)
    info = {"n_treated": int(d["treat"].sum()), "n_controls": int((d["treat"] == 0).sum())}
    if trim:
        keep = trim_to_overlap(d, ps)
        d = d.loc[keep].reset_index(drop=True)
        ps = propensity(d, drop)
        info["n_controls_trimmed"] = int((d["treat"] == 0).sum())
    est = {"diff": diff_means(d, outcome), "ols": ols(d, outcome, drop),
           "strata": stratified_att(d, ps, n_strata, outcome), "ipw": ipw_att(d, ps, outcome),
           "match": match_att(d, ps, outcome), "aipw": aipw_att(d, ps, outcome, drop)}
    return est, info


def bootstrap(treated: pd.DataFrame, controls: pd.DataFrame, trim: bool, B: int, seed: int,
              estimators=("diff", "ols", "strata", "ipw", "aipw"), **kw) -> dict:
    """Percentile intervals, resampling treated and controls separately. Matching is left out: the bootstrap is not
    valid for nearest-neighbour matching with a fixed number of matches (Abadie and Imbens 2008)."""
    rng = np.random.default_rng(seed)
    draws = {k: np.empty(B) for k in estimators}
    for b in range(B):
        tb = treated.iloc[rng.integers(0, len(treated), len(treated))]
        cb = controls.iloc[rng.integers(0, len(controls), len(controls))]
        e, _ = estimate_all(combine(tb, cb), trim, **kw)
        for k in estimators:
            draws[k][b] = e[k]
    return {k: [float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))] for k, v in draws.items()}
