"""Refund liability from a development triangle (project #088, part B).

Cohort = calendar month of the sale; development lag k = months between the sale month and the credit-note month.
At a cutoff T (end of a month) the provision is the refunds still to come, within a horizon of H months, on sales
invoiced up to T. Three estimators use only what is known at T:
- zero provision (what is booked without an accrual);
- chain-ladder: volume-weighted development factors of cumulative refunds by cohort;
- refund rate by lag: incremental refunds at lag k divided by the sales of the cohorts observed at lag k, applied to
  each open cohort's sales (an incremental, exposure-based method in the spirit of Bornhuetter–Ferguson / Cape Cod).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def triangle(sales: pd.DataFrame, refunds: pd.DataFrame, by: str | None = None):
    """sales: rows with sale_month (Period) and value; refunds: rows with sale_month, credit_month, value.
    Returns (S, R): S[cohort] sales, R[cohort, lag] incremental refunds, as numpy arrays on a common month index."""
    months = pd.period_range(sales["sale_month"].min(), sales["sale_month"].max(), freq="M")
    pos = {m: i for i, m in enumerate(months)}
    n = len(months)
    S = np.zeros(n)
    np.add.at(S, sales["sale_month"].map(pos).to_numpy(), sales["value"].to_numpy())
    R = np.zeros((n, n))
    i = refunds["sale_month"].map(pos).to_numpy()
    k = (refunds["credit_month"] - refunds["sale_month"]).apply(lambda x: x.n).to_numpy()
    np.add.at(R, (i, k), refunds["value"].to_numpy())
    return months, S, R


def observed_mask(n: int, t: int) -> np.ndarray:
    """Cell (cohort i, lag k) is known at cutoff index t if credit month i + k <= t."""
    i, k = np.indices((n, n))
    return (i + k <= t) & (i <= t)


def target(R: np.ndarray, t: int, horizon: int) -> float:
    """Actual refunds in months t+1..t+horizon on cohorts up to t."""
    n = R.shape[0]
    i, k = np.indices((n, n))
    sel = (i <= t) & (i + k > t) & (i + k <= t + horizon)
    return float(R[sel].sum())


def rate_by_lag(S: np.ndarray, R: np.ndarray, t: int, horizon: int, max_lag: int | None = None) -> float:
    n = R.shape[0]
    obs = observed_mask(n, t)
    est = 0.0
    for i in range(t + 1):
        for k in range(t - i + 1, t - i + horizon + 1):
            if k >= n:
                break
            rows = np.nonzero(obs[:, k])[0]                     # cohorts already observed at lag k
            if max_lag is not None and k > max_lag or len(rows) == 0:
                continue
            est += S[i] * R[rows, k].sum() / S[rows].sum()
    return est


def chain_ladder(S: np.ndarray, R: np.ndarray, t: int, horizon: int) -> float:
    n = R.shape[0]
    obs = observed_mask(n, t)
    C = np.cumsum(np.where(obs, R, 0.0), axis=1)
    f = np.ones(n)
    for k in range(n - 1):
        rows = np.nonzero(obs[:, k + 1])[0]                     # cohorts observed at k+1 (hence at k)
        den = C[rows, k].sum()
        f[k] = C[rows, k + 1].sum() / den if den > 0 and len(rows) else 1.0
    est = 0.0
    for i in range(t + 1):
        last = t - i                                            # last observed lag of cohort i
        c = C[i, last]
        for k in range(last, min(last + horizon, n - 1)):
            nxt = c * f[k]
            est += nxt - c
            c = nxt
    return est


def customer_arrays(sales: pd.DataFrame, refunds: pd.DataFrame, months: pd.PeriodIndex):
    """Per-customer sales by cohort and refunds by (cohort, lag), for the cluster bootstrap."""
    cust = pd.Index(sorted(set(sales["customer"]) | set(refunds["customer"])))
    pos = {m: i for i, m in enumerate(months)}
    n, c = len(months), len(cust)
    Sc = np.zeros((c, n))
    np.add.at(Sc, (cust.get_indexer(sales["customer"]), sales["sale_month"].map(pos).to_numpy()), sales["value"].to_numpy())
    Rc = np.zeros((c, n, n))
    k = (refunds["credit_month"] - refunds["sale_month"]).apply(lambda x: x.n).to_numpy()
    np.add.at(Rc, (cust.get_indexer(refunds["customer"]), refunds["sale_month"].map(pos).to_numpy(), k),
              refunds["value"].to_numpy())
    return Sc, Rc


def bootstrap_ratios(Sc, Rc, t_past: int, horizon: int, method, B: int = 100, seed: int = 88) -> np.ndarray:
    """actual / estimate at an earlier cutoff t_past whose horizon is already observed, under resampling of customers
    (each replicate recomputes both from its own customers). Uses only cells with credit month <= t_past + horizon."""
    rng = np.random.default_rng(seed + t_past)
    c = Sc.shape[0]
    out = np.empty(B)
    for b in range(B):
        w = np.bincount(rng.integers(0, c, c), minlength=c).astype(float)
        S = w @ Sc
        R = np.tensordot(w, Rc, axes=1)
        e = method(S, R, t_past, horizon)
        out[b] = target(R, t_past, horizon) / e if e > 0 else np.nan
    return out


def interval(Sc, Rc, t: int, horizon: int, method, estimate: float, level: float = 0.9, B: int = 100,
             first: int = 0) -> dict:
    """Prediction interval at cutoff t from the errors the same method made at every earlier cutoff whose horizon
    is complete by t (t_past + horizon <= t), with customer resampling. Nothing after t is used. `first` skips the
    earliest cutoffs, where too few cohorts have reached the horizon lags for the method to estimate them."""
    pasts = list(range(first, t - horizon + 1))
    if not pasts:
        return {"lo": np.nan, "hi": np.nan, "past_cutoffs": 0}
    r = np.concatenate([bootstrap_ratios(Sc, Rc, tp, horizon, method, B) for tp in pasts])
    r = r[np.isfinite(r)]
    a = (1 - level) / 2
    return {"lo": float(estimate * np.quantile(r, a)), "hi": float(estimate * np.quantile(r, 1 - a)),
            "past_cutoffs": len(pasts)}
