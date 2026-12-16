"""Revenue retention and account-lapse risk for a B2B wholesale base (project #095).

The Online Retail II customers are wholesalers buying from a UK gift supplier: repeat B2B accounts without a written
contract. Three questions, each with its own unit:

- Revenue bridge (account level, year over year): base revenue of the accounts active in a year splits into what was
  lost with accounts that stopped buying (churn), lost by accounts that bought less (contraction) and gained by
  accounts that bought more (expansion). GRR = (base − churn − contraction) / base, NRR = (base − churn − contraction
  + expansion) / base. Intervals by resampling accounts.
- When is an account lost? Without a contract there is no cancellation date, so "churn" is a silence threshold. The
  return curve measures, for established accounts silent for s days at a landmark date, the share that buys again in
  the following horizon. Landmarks repeat the same account, so intervals resample accounts (cluster bootstrap).
- Lapse risk: for accounts active at a cutoff, the probability of no purchase in the next horizon, scored from
  behaviour in a fixed lookback window, plus the MBG/NBD probability of zero purchases from the full history
  (P(alive) · Gamma–Poisson zero probability + 1 − P(alive)).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from customers import clv as C

DAY = pd.Timedelta(days=1)


def load(path) -> pd.DataFrame:
    inv = pd.read_csv(path, parse_dates=["timestamp"])
    inv["date"] = inv["timestamp"].dt.normalize()
    return inv


def window(inv: pd.DataFrame, start, end) -> pd.DataFrame:
    """Per-account totals for invoices with start <= date < end."""
    w = inv[(inv["date"] >= pd.Timestamp(start)) & (inv["date"] < pd.Timestamp(end))]
    g = w.groupby("customer")
    return pd.DataFrame({"rev": g["revenue"].sum(), "invoices": g["invoice"].nunique(), "days": g["date"].nunique(),
                         "last": g["date"].max(), "first": g["date"].min(), "lines": g["lines"].sum(),
                         "uk": g["country"].first().eq("United Kingdom")})


# ---------------------------------------------------------------- revenue bridge
def bridge_parts(base: np.ndarray, nxt: np.ndarray) -> dict:
    """Bridge components (sums) for accounts with base revenue > 0 and next-period revenue >= 0."""
    base, nxt = np.asarray(base, float), np.asarray(nxt, float)
    lost = nxt == 0
    down = (~lost) & (nxt < base)
    up = nxt > base
    B = base.sum()
    churn = base[lost].sum()
    contraction = (base[down] - nxt[down]).sum()
    expansion = (nxt[up] - base[up]).sum()
    return {"base": float(B), "accounts": int(len(base)), "churn": float(churn / B),
            "contraction": float(contraction / B), "expansion": float(expansion / B),
            "grr": float((B - churn - contraction) / B), "nrr": float(nxt.sum() / B),
            "logo_churn": float(lost.mean())}


def bridge(base, nxt, n_boot: int = 1000, seed: int = 0) -> dict:
    """Bridge with percentile intervals from resampling accounts."""
    base, nxt = np.asarray(base, float), np.asarray(nxt, float)
    out = bridge_parts(base, nxt)
    rng = np.random.default_rng(seed)
    keys = ["churn", "contraction", "expansion", "grr", "nrr", "logo_churn"]
    draws = {k: [] for k in keys}
    n = len(base)
    for _ in range(n_boot):
        i = rng.integers(0, n, n)
        p = bridge_parts(base[i], nxt[i])
        for k in keys:
            draws[k].append(p[k])
    out["ci"] = {k: [float(np.quantile(draws[k], 0.025)), float(np.quantile(draws[k], 0.975))] for k in keys}
    return out


# ---------------------------------------------------------------- return after silence
def landmarks(inv: pd.DataFrame, cutoffs, horizon_days: int, min_days: int = 2) -> pd.DataFrame:
    """One row per (account, cutoff) for accounts with >= min_days purchase days before the cutoff: silence (days
    since the last purchase), purchase days in the year before the cutoff, and whether they bought again within the
    horizon."""
    days = inv[["customer", "date"]].drop_duplicates()
    rows = []
    for c in cutoffs:
        c = pd.Timestamp(c)
        past = days[days["date"] < c]
        g = past.groupby("customer")["date"]
        n = g.size()
        last = g.max()
        ids = n[n >= min_days].index
        yr = past[past["date"] >= c - 365 * DAY].groupby("customer").size().reindex(ids).fillna(0)
        fut = days[(days["date"] >= c) & (days["date"] < c + horizon_days * DAY)]["customer"].unique()
        rows.append(pd.DataFrame({"customer": ids, "cutoff": c, "silence": (c - last.loc[ids]).dt.days.values,
                                  "year_days": yr.values, "returned": np.isin(ids, fut)}))
    return pd.concat(rows, ignore_index=True)


def cluster_rate(df: pd.DataFrame, by: str, n_boot: int = 500, seed: int = 0) -> pd.DataFrame:
    """Mean of `returned` per group `by` with percentile intervals from resampling accounts (all their landmarks)."""
    point = df.groupby(by)["returned"].agg(["mean", "size"])
    acc = df.groupby(["customer", by])["returned"].agg(["sum", "size"]).reset_index()
    ids = acc["customer"].unique()
    pos = {c: i for i, c in enumerate(ids)}
    acc["k"] = acc["customer"].map(pos)
    groups = list(point.index)
    S = np.zeros((len(ids), len(groups)))
    N = np.zeros((len(ids), len(groups)))
    gi = {g: j for j, g in enumerate(groups)}
    S[acc["k"].values, acc[by].map(gi).values] = acc["sum"].values
    N[acc["k"].values, acc[by].map(gi).values] = acc["size"].values
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(n_boot):
        w = np.bincount(rng.integers(0, len(ids), len(ids)), minlength=len(ids)).astype(float)
        with np.errstate(invalid="ignore", divide="ignore"):
            draws.append((w @ S) / (w @ N))
    D = np.array(draws)
    point["lo"] = np.nanquantile(D, 0.025, axis=0)
    point["hi"] = np.nanquantile(D, 0.975, axis=0)
    point["accounts"] = (N > 0).sum(axis=0)
    return point


# ---------------------------------------------------------------- lapse risk
FEATURES = ["log_recency", "log_invoices", "log_revenue", "trend", "lines_per_invoice", "uk"]


def cohort(inv: pd.DataFrame, cutoff, lookback_days: int, horizon_days: int, min_invoices: int = 2) -> pd.DataFrame:
    """Accounts with >= min_invoices invoices in the lookback before the cutoff, their lookback features and the
    lapse label (no invoice in the horizon after the cutoff). Features use the lookback only, so they mean the same
    thing at any cutoff."""
    c = pd.Timestamp(cutoff)
    lb = window(inv, c - lookback_days * DAY, c)
    lb = lb[lb["invoices"] >= min_invoices].copy()
    half = c - (lookback_days // 2) * DAY
    recent = window(inv, half, c)["rev"].reindex(lb.index).fillna(0)
    older = window(inv, c - lookback_days * DAY, half)["rev"].reindex(lb.index).fillna(0)
    fut = window(inv, c, c + horizon_days * DAY)
    lb["recency"] = (c - lb["last"]).dt.days
    lb["log_recency"] = np.log1p(lb["recency"])
    lb["log_invoices"] = np.log(lb["invoices"])
    lb["log_revenue"] = np.log(lb["rev"])
    lb["trend"] = np.log1p(recent) - np.log1p(older)
    lb["lines_per_invoice"] = np.log(lb["lines"] / lb["invoices"])
    lb["uk"] = lb["uk"].astype(float)
    lb["next_rev"] = fut["rev"].reindex(lb.index).fillna(0.0)
    lb["lapse"] = lb["next_rev"].eq(0)
    return lb


def mbg_p_zero(params, x, t_x, T, t) -> np.ndarray:
    """MBG/NBD probability of no purchase in (T, T + t]. A customer who is still active can only drop out right after
    a purchase, so zero purchases means either already inactive, or active with no Poisson event; given activity the
    rate posterior is Gamma(r + x, α + T)."""
    r, alpha, a, b = params
    x, T = np.asarray(x, float), np.asarray(T, float)
    pa = C.mbg_p_alive(params, x, t_x, T)
    return (1 - pa) + pa * ((alpha + T) / (alpha + T + t)) ** (r + x)


def history_summary(inv: pd.DataFrame, cutoff, unit_days: float = 7.0) -> pd.DataFrame:
    """x (repeat purchase days), t_x and T in weeks from each account's first purchase to the cutoff."""
    c = pd.Timestamp(cutoff)
    d = inv[inv["date"] < c][["customer", "date"]].drop_duplicates()
    g = d.groupby("customer")["date"]
    first, last = g.min(), g.max()
    return pd.DataFrame({"x": g.size() - 1, "t_x": (last - first).dt.days / unit_days,
                         "T": (c - first).dt.days / unit_days})


def lift_table(y, score, value, shares=(0.1, 0.2, 0.3)) -> list[dict]:
    """Share of lapses and of lapsed base revenue caught in the top share of accounts by score."""
    y, s, v = np.asarray(y, bool), np.asarray(score, float), np.asarray(value, float)
    order = np.argsort(-s, kind="stable")
    out = []
    for q in shares:
        top = order[: int(round(q * len(s)))]
        out.append({"share": q, "lapses": float(y[top].sum() / y.sum()),
                    "revenue": float(v[top][y[top]].sum() / v[y].sum()), "rate": float(y[top].mean())})
    return out
