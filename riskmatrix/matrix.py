"""Risk matrices against the quantity they stand for (project #086).

A 5 × 5 risk matrix bins likelihood and impact into ordinal levels, scores each cell as L × I and colours the score.
Cox (2008, Risk Analysis 28:497–512) showed that this loses and can invert information: two hazards whose expected
losses differ by an order of magnitude can share a cell, and a hazard can land in a "higher" cell than one with larger
expected loss. Here the hazards are real: OSHA severe-injury events in US manufacturing, with likelihood = reports per
year and impact = share of reports with an amputation or loss of an eye, so the product of the two axes is the expected
number of amputations or eye losses per year. The matrix is then judged against that product, which is exactly what it
claims to rank.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

BANDS = [(1, 4, "baixo"), (5, 9, "médio"), (10, 14, "alto"), (15, 25, "crítico")]
FREQ_EDGES = (3, 10, 30, 100)            # reports per year: rare … frequent (log-spaced, factor ≈ 3)
IMPACT_EDGES = (0.05, 0.20, 0.40, 0.60)  # share of reports with amputation or eye loss


def hazards(df: pd.DataFrame, years: float, min_reports: int) -> pd.DataFrame:
    """One row per OIICS event code: reports, reports per year, severe reports and their share, expected severe per
    year. `df` needs columns event, event_title and severe (bool)."""
    g = df.groupby("event").agg(n=("severe", "size"), k=("severe", "sum"), title=("event_title", "first"))
    g = g[g["n"] >= min_reports].copy()
    g["freq"] = g["n"] / years
    g["p"] = g["k"] / g["n"]
    g["risk"] = g["freq"] * g["p"]
    return g.sort_values("risk", ascending=False)


def level(x, edges) -> np.ndarray:
    """Ordinal level 1 … len(edges)+1: values below edges[0] are 1, at or above edges[-1] are the top level."""
    return np.searchsorted(np.asarray(edges, float), np.asarray(x, float), side="right") + 1


def band(score) -> np.ndarray:
    s = np.asarray(score)
    out = np.empty(s.shape, dtype=object)
    for lo, hi, name in BANDS:
        out[(s >= lo) & (s <= hi)] = name
    return out


def classify(freq, p, freq_edges=FREQ_EDGES, impact_edges=IMPACT_EDGES) -> pd.DataFrame:
    L, I = level(freq, freq_edges), level(p, impact_edges)
    return pd.DataFrame({"L": L, "I": I, "score": L * I, "band": band(L * I)})


def agreement(score, risk, ratio_reversal: float = 2.0, ratio_tie: float = 10.0) -> dict:
    """How the matrix order matches the risk order.

    - Kendall τ-b between score and risk.
    - Reversals: pairs where the matrix score is strictly higher for the hazard with the smaller risk, and the risks
      differ by more than `ratio_reversal` (so near-ties do not count).
    - Hidden gaps: pairs with the same score whose risks differ by more than `ratio_tie`.
    Pairs with zero risk on either side count as differing by more than any ratio when only one is zero.
    """
    s, r = np.asarray(score, float), np.asarray(risk, float)
    tau = kendalltau(s, r).statistic
    rev = gap = comparable = 0
    for i, j in itertools.combinations(range(len(s)), 2):
        hi, lo = (i, j) if r[i] >= r[j] else (j, i)
        if r[hi] == 0:
            continue
        ratio = np.inf if r[lo] == 0 else r[hi] / r[lo]
        if ratio <= 1:
            continue
        comparable += 1
        if s[lo] > s[hi] and ratio > ratio_reversal:
            rev += 1
        if s[lo] == s[hi] and ratio > ratio_tie:
            gap += 1
    return {"tau": float(tau), "pairs": comparable, "reversals": rev, "gaps": gap}


def stability(n, k, years: float, n_boot: int = 2000, seed: int = 0, **edges) -> np.ndarray:
    """Share of draws in which each hazard keeps its band. A draw keeps the hazard's true rate and severity at the
    observed values: reports ~ Poisson(n), severe ~ Binomial(reports, k/n)."""
    rng = np.random.default_rng(seed)
    n, k = np.asarray(n, float), np.asarray(k, float)
    base = classify(n / years, k / n, **edges)["band"].values
    same = np.zeros(len(n))
    for _ in range(n_boot):
        nb = rng.poisson(n)
        kb = rng.binomial(nb, np.divide(k, n))
        pb = np.divide(kb, nb, out=np.zeros(len(n)), where=nb > 0)
        same += classify(nb / years, pb, **edges)["band"].values == base
    return same / n_boot


def risk_interval(n, k, years: float, n_boot: int = 2000, seed: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Percentile interval of expected severe reports per year (k / years) from Poisson draws of k."""
    rng = np.random.default_rng(seed)
    d = rng.poisson(np.asarray(k, float)[None, :], size=(n_boot, len(k))) / years
    return np.quantile(d, 0.025, axis=0), np.quantile(d, 0.975, axis=0)


def rank_corr(a, b) -> float:
    return float(spearmanr(a, b).statistic)
