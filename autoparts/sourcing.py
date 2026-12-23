"""How Brazilian cities buy imported auto parts: frequency, concentration of origins and lasting of relationships.

Unit names: a *line* is a municipality x HS heading (what is bought and where the importer is registered); a
*relationship* is a line x country of origin. The source has no company names, so a line can add up several importers
and an origin can hide several suppliers. All functions take the monthly table year, month, heading, city, country,
fob_usd, kg.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LINE = ["city", "heading"]
REL = [*LINE, "country"]
FEATURES = ["months", "recency", "log_value", "share", "log_origins", "log_line", "growth", "older"]


def add_time(t: pd.DataFrame) -> pd.DataFrame:
    """Month index `m` counted from January of the first year; rows without value are dropped."""
    t = t[t["fob_usd"] > 0].copy()
    t["m"] = (t["year"] - t["year"].min()) * 12 + t["month"] - 1
    return t


def hhi(values) -> float:
    """Herfindahl-Hirschman index (0-1) of a vector of amounts."""
    v = np.asarray(values, float)
    return float(np.sum((v / v.sum()) ** 2))


def lines(t: pd.DataFrame) -> pd.DataFrame:
    """One row per line and year: value, active months, origins, HHI of origins and the largest origin's share."""
    o = t.groupby(["year", *LINE, "country"], as_index=False)["fob_usd"].sum()
    g = o.groupby(["year", *LINE])["fob_usd"]
    o["share"] = o["fob_usd"] / g.transform("sum")
    o["sq"] = o["share"] ** 2
    out = o.groupby(["year", *LINE]).agg(value=("fob_usd", "sum"), origins=("country", "size"), hhi=("sq", "sum"),
                                         top_share=("share", "max")).reset_index()
    top = o.sort_values("share", ascending=False).drop_duplicates(["year", *LINE])[["year", *LINE, "country"]]
    months = t.drop_duplicates(["year", "month", *LINE]).groupby(["year", *LINE]).size().rename("months").reset_index()
    return out.merge(top.rename(columns={"country": "top"}), on=["year", *LINE]).merge(months, on=["year", *LINE])


def wmean(x, w) -> float:
    return float(np.average(np.asarray(x, float), weights=np.asarray(w, float)))


def shift_share(t: pd.DataFrame, country: str, y0: int, y1: int) -> dict:
    """Change of one origin's share of value between two years, split over lines.

    within: lines kept their weight and changed origin; between: weight moved among lines present in both years;
    entry and exit: lines present in one year only, measured against the overall share of the first year. The four
    parts add up exactly to the change (Foster-Haltiwanger-Krizan with the cross term split evenly).
    """
    def cell(y):
        d = t[t["year"] == y]
        g = d.groupby(LINE)["fob_usd"].sum()
        c = d[d["country"] == country].groupby(LINE)["fob_usd"].sum().reindex(g.index, fill_value=0)
        return g / g.sum(), c / g
    (w0, s0), (w1, s1) = cell(y0), cell(y1)
    S0, S1 = float((w0 * s0).sum()), float((w1 * s1).sum())
    both = w0.index.intersection(w1.index)
    new, gone = w1.index.difference(w0.index), w0.index.difference(w1.index)
    a, b, p, q = w0[both], w1[both], s0[both], s1[both]
    return {"start": S0, "end": S1, "within": float(((a + b) / 2 * (q - p)).sum()),
            "between": float(((b - a) * ((p + q) / 2 - S0)).sum()),
            "entry": float((w1[new] * (s1[new] - S0)).sum()), "exit": float((-w0[gone] * (s0[gone] - S0)).sum())}


def spells(t: pd.DataFrame, gap: int = 12) -> pd.DataFrame:
    """Relationship spells: a run of purchases with no silence of `gap` months or more.

    Duration goes from the first to the last purchase month (inclusive). A spell is over only when `gap` months of
    silence were observed; otherwise it is censored. Spells starting in the first `gap` months may have begun before
    the data and are flagged `left`.
    """
    d = t.groupby([*REL, "m"], as_index=False)["fob_usd"].sum().sort_values([*REL, "m"])
    end = int(t["m"].max())
    k = d.groupby(REL, sort=False).ngroup().values
    m = d["m"].values
    new = np.r_[True, (k[1:] != k[:-1]) | (m[1:] - m[:-1] > gap)]
    d["spell"] = np.cumsum(new)
    s = d.groupby("spell").agg(**{c: (c, "first") for c in REL}, start=("m", "min"), last=("m", "max"),
                               months=("m", "size"), value=("fob_usd", "sum")).reset_index(drop=True)
    s["over"] = end - s["last"] >= gap
    s["duration"] = s["last"] - s["start"] + 1
    s["left"] = s["start"] < gap
    return s


def panel(t: pd.DataFrame, cuts, min_value: float = 10_000, min_months: int = 2, horizon: int = 12) -> pd.DataFrame:
    """Relationships alive at each cut month, described with the 12 months before it only.

    The target `lost` says that nothing was bought from that origin in the `horizon` months after the cut.
    """
    out = []
    for c in cuts:
        w = t[(t["m"] >= c - 12) & (t["m"] < c)]
        g = w.groupby(REL).agg(value=("fob_usd", "sum"), months=("m", "nunique"), last=("m", "max")).reset_index()
        half = w[w["m"] >= c - 6].groupby(REL)["fob_usd"].sum()
        g = g.merge(half.rename("recent").reset_index(), on=REL, how="left").fillna({"recent": 0})
        L = g.groupby(LINE)["value"]
        g["line"], g["origins"] = L.transform("sum"), L.transform("size")
        g = g[(g["value"] >= min_value) & (g["months"] >= min_months)]
        old = t.loc[(t["m"] < c - 12) & (t["m"] >= c - 24), REL].drop_duplicates().assign(older=1.0)
        nxt = t.loc[(t["m"] >= c) & (t["m"] < c + horizon), REL].drop_duplicates().assign(kept=1.0)
        g = g.merge(old, on=REL, how="left").merge(nxt, on=REL, how="left").fillna({"older": 0.0, "kept": 0.0})
        g["cut"], g["lost"] = c, 1 - g["kept"]
        out.append(g)
    d = pd.concat(out, ignore_index=True)
    return d.assign(recency=d["cut"] - 1 - d["last"], log_value=np.log10(d["value"]), share=d["value"] / d["line"],
                    log_origins=np.log10(d["origins"]), log_line=np.log10(d["line"]), growth=d["recent"] / d["value"])


def stability(t: pd.DataFrame, L: pd.DataFrame, min_value: float = 100_000) -> pd.DataFrame:
    """Concentration of a line in one year against how uneven its purchases were in the next (CV of the 4 quarters)."""
    q = t.assign(q=(t["month"] - 1) // 3).groupby(["year", *LINE, "q"])["fob_usd"].sum().unstack("q").reindex(columns=range(4)).fillna(0)
    cv = (q.std(axis=1, ddof=0) / q.mean(axis=1)).rename("cv_next").reset_index()
    cv["year"] -= 1
    return L[L["value"] >= min_value].merge(cv, on=["year", *LINE])
