"""Purchase-to-pay measures on the item and event tables of `p2p.log`.

One row per purchase order item with the first time of each milestone (order, goods receipt, invoice, payment). Items
still open when the log was extracted are right-censored there; deleted items are censored at deletion. Compliance
checks compare the order of the milestones, and the features for the delay model use only what was known when the item
was created: a supplier's history counts an earlier item only after its outcome was observable.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DAY = np.timedelta64(1, "D")
MILESTONES = {"created": "Create Purchase Order Item", "received": "Record Goods Receipt",
              "invoiced": "Record Invoice Receipt", "vendor_invoice": "Vendor creates invoice", "paid": "Clear Invoice",
              "deleted": "Delete Purchase Order Item", "price_change": "Change Price", "qty_change": "Change Quantity",
              "invoice_cancel": "Cancel Invoice Receipt", "receipt_cancel": "Cancel Goods Receipt",
              "unblocked": "Remove Payment Block"}
REWORK = ("price_change", "qty_change", "invoice_cancel", "receipt_cancel")
FEATURES = ["log_value", "log_lines", "new_vendor", "log_vendor_n", "vendor_late", "vendor_log_days", "weekday"]


def milestones(cases: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Cases plus the first timestamp of each milestone, the order value and who created and who received the item."""
    out = cases.reset_index(drop=True).copy()
    act = events["activity"].astype(str)
    for name, activity in MILESTONES.items():
        out[name] = events[act == activity].groupby("item")["time"].min().reindex(out.index)
    made = events[act == MILESTONES["created"]].drop_duplicates("item").set_index("item")
    got = events[act == MILESTONES["received"]].drop_duplicates("item").set_index("item")
    out["value"] = made["value"].reindex(out.index)
    out["creator"] = made["user"].astype(str).reindex(out.index)
    out["receiver"] = got["user"].astype(str).reindex(out.index)
    return out


def variants(events: pd.DataFrame) -> pd.Series:
    """Number of items per distinct sequence of activities (in the order of the log)."""
    codes, _ = pd.factorize(events["activity"].astype(str))
    seq = pd.Series(codes).groupby(events["item"].values).agg(tuple)
    return seq.value_counts()


def durations(d: pd.DataFrame, target: str, end: pd.Timestamp, start: str = "created") -> tuple[np.ndarray, np.ndarray]:
    """Days from `start` to the milestone and whether it was seen; the rest censored at deletion or at the extraction."""
    seen = d[target].notna() & (d[target] <= end)
    stop = d["deleted"].where(d["deleted"] < end, end).fillna(end)
    t = d[target].where(seen, stop) - d[start]
    return np.maximum(t.values / DAY, 0.0), seen.values


def km(t: np.ndarray, e: np.ndarray, at) -> np.ndarray:
    """Kaplan-Meier survival S(t) at the given times."""
    t, e = np.asarray(t, float), np.asarray(e, bool)
    u, inv = np.unique(t, return_inverse=True)
    d = np.bincount(inv, weights=e, minlength=len(u))
    n = np.bincount(inv, minlength=len(u))
    risk = n[::-1].cumsum()[::-1]
    s = np.cumprod(1 - d / risk)
    i = np.searchsorted(u, np.asarray(at, float), side="right") - 1
    return np.where(i >= 0, s[np.maximum(i, 0)], 1.0)


def km_quantile(t, e, q: float = 0.5) -> float:
    """First time at which a fraction q of the items has reached the milestone (NaN if never)."""
    u = np.unique(np.asarray(t, float)[np.asarray(e, bool)])
    s = km(t, e, u)
    hit = np.nonzero(s <= 1 - q + 1e-12)[0]
    return float(u[hit[0]]) if len(hit) else float("nan")


def compliance(d: pd.DataFrame) -> dict[str, np.ndarray]:
    """Boolean rows for each breach. The supplier's invoice carries a date only, so it must precede the order by a full day."""
    human = ~d["creator"].str.startswith("batch") & (d["creator"] != "NONE")
    return {"invoice_before_order": (d["created"].dt.normalize() - d["vendor_invoice"].dt.normalize() > pd.Timedelta(days=1)).values,
            "paid_before_receipt": (d["paid"].notna() & d["received"].notna() & (d["paid"] < d["received"])).values,
            "paid_without_receipt": (d["paid"].notna() & d["received"].isna()).values,
            "same_person": (human & (d["creator"] == d["receiver"])).values}


def within(y: np.ndarray, X: np.ndarray, groups: list[np.ndarray], tol: float = 1e-9, it: int = 500):
    """Remove several sets of group means by alternating projections (the Frisch-Waugh step of a fixed-effects fit)."""
    Z = np.column_stack([y, X]).astype(float)
    codes = [np.unique(g, return_inverse=True)[1] for g in groups]
    sizes = [np.bincount(c).astype(float) for c in codes]
    for _ in range(it):
        before = Z.copy()
        for c, n in zip(codes, sizes):
            for j in range(Z.shape[1]):
                Z[:, j] -= (np.bincount(c, weights=Z[:, j]) / n)[c]
        if np.abs(Z - before).max() < tol:
            break
    return Z[:, 0], Z[:, 1:]


def fe_ols(y, X, groups: list[np.ndarray], cluster: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """OLS with fixed effects for each grouping and standard errors clustered on `cluster` (CR1)."""
    y, X = within(np.asarray(y, float), np.asarray(X, float), groups)
    XtX = np.linalg.inv(X.T @ X)
    b = XtX @ X.T @ y
    c = np.unique(cluster, return_inverse=True)[1]
    g = c.max() + 1
    u = (y - X @ b)[:, None] * X
    s = np.column_stack([np.bincount(c, weights=u[:, j], minlength=g) for j in range(X.shape[1])])
    return b, np.sqrt(np.diag(XtX @ (s.T @ s) @ XtX) * g / (g - 1))


def icc(y: np.ndarray, group: np.ndarray) -> float:
    """Share of the variance between groups: one-way random effects, unbalanced ANOVA estimator."""
    y = np.asarray(y, float)
    c = np.unique(group, return_inverse=True)[1]
    n = np.bincount(c).astype(float)
    k, N = len(n), len(y)
    m = np.bincount(c, weights=y) / n
    ssb, ssw = float(np.sum(n * (m - y.mean()) ** 2)), float(np.sum((y - m[c]) ** 2))
    msw = ssw / (N - k)
    sb = max((ssb / (k - 1) - msw) / ((N - np.sum(n ** 2) / N) / (k - 1)), 0.0)
    return float(sb / (sb + msw))


def history(d: pd.DataFrame, late_days: int, prior: float = 20.0) -> pd.DataFrame:
    """Supplier history at the creation of each item, without look-ahead.

    An earlier item enters the late rate only `late_days` after its own creation, when it was known to be late or not,
    and enters the mean log delivery time only once received. Both are shrunk to the overall value known at that moment
    (weight of `prior` items), so a new supplier starts at the average.
    """
    n = len(d)
    known = (d["created"] + pd.Timedelta(days=late_days)).values
    late = ~((d["received"] - d["created"]) <= pd.Timedelta(days=late_days)).values
    dead = (d["deleted"].notna() & d["received"].isna()).values
    days = np.log1p(np.maximum((d["received"] - d["created"]).values / DAY, 0.0))
    created, vendor = d["created"].values, np.unique(d["vendor"].values, return_inverse=True)[1]
    got = d["received"].notna().values
    late_ok = ~dead
    out = np.zeros((n, 4))

    def running(times, values, keep, who):
        """Count and sum of values with time < each item's creation, for the same vendor (or everyone)."""
        cnt, tot = np.zeros(n), np.zeros(n)
        idx = np.nonzero(keep)[0]
        src = pd.DataFrame({"g": who[idx], "t": times[idx], "v": values[idx]}).sort_values(["g", "t"])
        for g, rows in pd.DataFrame({"g": who, "t": created}).groupby("g").groups.items():
            a, b = np.searchsorted(src["g"].values, [g, g + 1])
            pos = np.searchsorted(src["t"].values[a:b], created[rows], side="left")
            cs = np.r_[0.0, np.cumsum(src["v"].values[a:b])]
            cnt[rows], tot[rows] = pos, cs[pos]
        return cnt, tot

    all_ = np.zeros(n, int)
    for j, (times, values, keep) in enumerate([(known, late.astype(float), late_ok), (d["received"].values, days, got)]):
        cv, sv = running(times, values, keep, vendor)
        ca, sa = running(times, values, keep, all_)
        base = np.where(ca > 0, sa / np.maximum(ca, 1), np.nan)
        out[:, 2 * j], out[:, 2 * j + 1] = cv, (sv + prior * base) / (cv + prior)
    return pd.DataFrame({"vendor_n": out[:, 0], "vendor_late": out[:, 1], "vendor_log_days": out[:, 3]}, index=d.index)


def design(d: pd.DataFrame, hist: pd.DataFrame, areas: list[str]) -> pd.DataFrame:
    """Features known when the item is created."""
    lines = d.groupby(["po", "created"])["value"].transform("size")
    X = pd.DataFrame({"log_value": np.log10(d["value"].clip(lower=1)), "log_lines": np.log10(lines),
                      "new_vendor": (hist["vendor_n"] == 0).astype(float), "log_vendor_n": np.log10(1 + hist["vendor_n"]),
                      "vendor_late": hist["vendor_late"], "vendor_log_days": hist["vendor_log_days"],
                      "weekday": (d["created"].dt.weekday >= 3).astype(float)}, index=d.index)
    for a in areas:
        X["area_" + a] = (d["area"] == a).astype(float)
    return X


def auc(y: np.ndarray, s: np.ndarray, w: np.ndarray | None = None) -> float:
    """Area under the ROC curve with optional integer weights and ties counted half."""
    y = np.asarray(y, float)
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    u, inv = np.unique(s, return_inverse=True)
    p, n = np.bincount(inv, weights=w * y, minlength=len(u)), np.bincount(inv, weights=w * (1 - y), minlength=len(u))
    return float(np.sum(p * (np.cumsum(n) - n / 2)) / (p.sum() * n.sum()))
