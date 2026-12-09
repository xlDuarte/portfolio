"""Frequency × severity and Tweedie GLMs for claim costs with exposure (#025, #026).

Data preparation follows the usual treatment of freMTPL2 (Noll, Salzmann and Wüthrich, 2018; scikit-learn's Tweedie
example): claim counts = claims with a cost record, capped at 4, exposure at 1 year, single claims capped at 200 000 (the excess is reported as a
large-loss load), vehicle age capped at 20, bonus-malus at 150, log density.
- Frequency: Poisson GLM, log link, offset log(exposure).
- Severity: gamma GLM, log link, on the mean claim of each policy with claims, weight = number of claims.
- Pure premium: product of the two, or a single Tweedie GLM on cost per year (weight = exposure) with power p chosen by
  profile likelihood (Dunn and Smyth series for the compound Poisson–gamma density).
Ranking quality: Lorenz curve of losses ordered by predicted risk and its normalised Gini.
"""
from __future__ import annotations

import gc
import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd
from scipy import special

CAT = ["VehPower", "VehAgeBin", "DrivAgeBin", "VehBrand", "VehGas", "Region", "Area"]
CAP_CLAIM = 200_000.0


def prepare(freq: pd.DataFrame, sev: pd.DataFrame) -> pd.DataFrame:
    df = freq.copy()
    df["IDpol"] = df["IDpol"].astype(int)
    s = sev.copy()
    s["IDpol"] = s["IDpol"].astype(int)
    s["capped"] = s["ClaimAmount"].clip(upper=CAP_CLAIM)
    agg = s.groupby("IDpol").agg(n_sev=("capped", "size"), amount=("capped", "sum"), amount_raw=("ClaimAmount", "sum"))
    df = df.merge(agg, left_on="IDpol", right_index=True, how="left")
    df[["n_sev", "amount", "amount_raw"]] = df[["n_sev", "amount", "amount_raw"]].fillna(0)
    df["ClaimNb_file"] = df["ClaimNb"]
    # The count file and the cost file disagree for ~9 000 policies (claims without a cost record). The product
    # frequency × severity must count the claims that have a cost, so the modelled count is the number of cost
    # records (as in scikit-learn's Tweedie example, which zeroes ClaimNb where there is no amount).
    df["ClaimNb"] = df["n_sev"].clip(upper=4)
    df["Exposure"] = df["Exposure"].clip(upper=1.0)
    df["VehPower"] = df["VehPower"].clip(upper=12).astype(str)
    df["VehAgeBin"] = pd.cut(df["VehAge"].clip(upper=20), [-1, 0, 2, 5, 10, 15, 20]).astype(str)
    df["DrivAgeBin"] = pd.cut(df["DrivAge"], [17, 20, 25, 30, 40, 50, 60, 70, 120]).astype(str)
    df["logBM"] = np.log(df["BonusMalus"].clip(upper=150))
    df["logDensity"] = np.log(df["Density"])
    for c in ["VehBrand", "VehGas", "Region", "Area"]:
        df[c] = df[c].astype(str)
    df["pure"] = df["amount"] / df["Exposure"]
    return df


def design(df: pd.DataFrame, levels: dict | None = None) -> tuple[np.ndarray, list[str], dict]:
    """Intercept, logBM, logDensity and one-hot categoricals (reference = most frequent level in training)."""
    if levels is None:
        levels = {c: df[c].value_counts().index.tolist() for c in CAT}
    cols = [np.ones(len(df)), df["logBM"].to_numpy(), df["logDensity"].to_numpy()]
    names = ["const", "logBM", "logDensity"]
    for c in CAT:
        v = df[c].to_numpy()
        for lev in levels[c][1:]:
            cols.append((v == lev).astype(float))
            names.append(f"{c}={lev}")
    return np.column_stack(cols), names, levels


def fit_glm(family: str, y, X, offset=None, var_weights=None, var_power: float | None = None):
    import statsmodels.api as sm
    fam = {"poisson": sm.families.Poisson(), "gamma": sm.families.Gamma(sm.families.links.Log())}.get(family)
    if family == "tweedie":
        fam = sm.families.Tweedie(var_power=var_power, link=sm.families.links.Log())
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = sm.GLM(y, X, family=fam, offset=offset, var_weights=var_weights).fit(maxiter=100)
    # Keep only the summaries: the full results object holds several copies of the data (GBs at this size).
    out = SimpleNamespace(params=np.asarray(res.params), bse=np.asarray(res.bse), scale=float(res.scale),
                          pearson_chi2=float(res.pearson_chi2), df_resid=float(res.df_resid),
                          deviance=float(res.deviance))
    del res
    gc.collect()
    return out


def tweedie_loglik(y, mu, phi, p, w=None, n_max: int = 60) -> np.ndarray:
    """Log density of the Tweedie compound Poisson–gamma (1 < p < 2), with dispersion phi / w.
    y = 0: exp(−λ); y > 0: Σ_N Poisson(N; λ) Gamma(y; N α, scale γ), λ = μ^{2−p} / (φ'(2−p)),
    α = (2−p)/(p−1), γ = φ'(p−1) μ^{p−1}."""
    y, mu = np.asarray(y, float), np.asarray(mu, float)
    w = np.ones_like(y) if w is None else np.asarray(w, float)
    ph = phi / w
    lam = mu ** (2 - p) / (ph * (2 - p))
    alpha = (2 - p) / (p - 1)
    gam = ph * (p - 1) * mu ** (p - 1)
    out = -lam.copy()
    pos = y > 0
    if pos.any():
        yp, lp, gp = y[pos], lam[pos], gam[pos]
        N = np.arange(1, n_max + 1)[None, :]
        terms = (N * np.log(lp)[:, None] - lp[:, None] - special.gammaln(N + 1)
                 + (N * alpha - 1) * np.log(yp)[:, None] - yp[:, None] / gp[:, None]
                 - special.gammaln(N * alpha) - N * alpha * np.log(gp)[:, None])
        out[pos] = special.logsumexp(terms, axis=1)
    return out


def fit_tweedie(y, X, w, p: float) -> np.ndarray:
    """Unpenalised Tweedie GLM with log link by L-BFGS (scikit-learn), memory-light at this size. X includes the
    constant column; returns coefficients aligned with X."""
    from sklearn.linear_model import TweedieRegressor
    m = TweedieRegressor(power=p, alpha=0.0, link="log", solver="lbfgs", max_iter=2000, tol=1e-8)
    m.fit(X[:, 1:], y, sample_weight=w)
    return np.concatenate([[m.intercept_], m.coef_])


def tweedie_profile(y, X, w, powers) -> dict:
    """Profile log-likelihood over the power p (φ by Pearson's estimator at each p)."""
    out = {}
    for p in powers:
        beta = fit_tweedie(y, X, w, p)
        mu = np.exp(X @ beta)
        phi = float(np.sum(w * (y - mu) ** 2 / mu ** p) / (len(y) - X.shape[1]))
        out[float(p)] = {"loglik": float(tweedie_loglik(y, mu, phi, p, w).sum()), "phi": phi}
    return out


def lorenz(pred_risk: np.ndarray, exposure: np.ndarray, losses: np.ndarray, n_points: int = 101) -> dict:
    """Ordered Lorenz curve: policies sorted from lowest to highest predicted risk; cumulative share of exposure vs
    cumulative share of losses. Gini = 1 − 2 × area under the curve (higher is better ranking)."""
    order = np.argsort(pred_risk, kind="stable")
    e = np.cumsum(exposure[order]) / exposure.sum()
    l_ = np.cumsum(losses[order]) / losses.sum()
    gini = 1 - 2 * np.trapezoid(np.concatenate([[0], l_]), np.concatenate([[0], e]))
    grid = np.linspace(0, 1, n_points)
    return {"gini": float(gini), "x": grid.tolist(), "y": np.interp(grid, np.concatenate([[0], e]),
                                                                    np.concatenate([[0], l_])).tolist()}


def poisson_deviance(y, mu, w=None) -> float:
    y, mu = np.asarray(y, float), np.asarray(mu, float)
    w = np.ones_like(y) if w is None else np.asarray(w, float)
    t = np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0.0) - (y - mu)
    return float(2 * np.sum(w * t) / np.sum(w))


def gamma_deviance(y, mu, w=None) -> float:
    y, mu = np.asarray(y, float), np.asarray(mu, float)
    w = np.ones_like(y) if w is None else np.asarray(w, float)
    return float(2 * np.sum(w * (-np.log(y / mu) + (y - mu) / mu)) / np.sum(w))
