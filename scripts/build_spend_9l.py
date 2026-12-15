"""Phase 9l: spend analytics (#089) on the real contract obligations of the US Department of the Interior,
fiscal years 2016–2025 (USAspending, public domain). Spend map and supplier concentration, competition and single
offers, bunching below the simplified acquisition threshold before and after it rose from $150k to $250k, and the
end-of-year spending surge against Liebman & Mahoney (2017). Writes site/data/spend-9l.json.

    python scripts/fetch_hf.py fetch usaspending-interior
    python scripts/build_spend_9l.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow
import pyarrow.parquet as pq
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from spend import analytics as S  # noqa: E402

DATA = ROOT / "data" / "external" / "hf" / "usaspending-interior" / "contracts"
OUT = ROOT / "site" / "data" / "spend-9l.json"
PRE_END = "2018-06-01"          # SAT $150k: FY2016–FY2017 and Oct 2017–May 2018
POST_FY = 2019                  # SAT $250k in force: FY2019 onward (Jun–Sep 2018 left out as transition)
THRESHOLDS = (150_000, 250_000)
PLACEBOS = [125_000, 175_000, 200_000, 225_000, 275_000, 300_000, 325_000, 350_000, 375_000, 400_000]
BUNCH = {"width": 100_000, "binw": 2_500, "below": 15_000, "above": 15_000, "degree": 5,
         "round_steps": (100_000, 50_000, 25_000, 10_000)}
NEAR = 10_000                   # window for the below/above share
RECENT = range(2021, 2026)      # pooled years for the category table
SEED = 89
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 4))  # noqa: E731


def load() -> pd.DataFrame:
    files = sorted(glob.glob(str(DATA / "fiscal_year=*" / "agency=014" / "part.parquet")))
    if not files:
        raise SystemExit("run: python scripts/fetch_hf.py fetch usaspending-interior")
    raw = pd.concat([pq.read_table(f, columns=S.COLUMNS).to_pandas() for f in files], ignore_index=True)
    return raw


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method="wilson")
    return [r4(lo), r4(hi)]


def share(mask) -> dict:
    m = np.asarray(mask, bool)
    return {"p": r4(m.mean()), "ci": wilson(int(m.sum()), len(m)), "n": int(len(m))}


def spend_map(d: pd.DataFrame) -> dict:
    years = []
    for fy, g in d.groupby("fy"):
        c = S.concentration(g.groupby("supplier")["federal_action_obligation"].sum())
        years.append({"fy": int(fy), "obligated": r4(g["federal_action_obligation"].sum()), "actions": int(len(g)),
                      "suppliers": c["suppliers"], "top10": r4(c["top10"]), "top1pct": r4(c["top1pct"]),
                      "for80": c["for80"], "for80_share": r4(c["for80_share"]), "gini": r4(c["gini"]),
                      "hhi": r4(c["hhi"])})
    last = d[d["fy"] == d["fy"].max()]
    by_sup = last.groupby("supplier")["federal_action_obligation"].sum()
    lor = S.concentration(by_sup)["lorenz"]
    named = last.assign(name=last["recipient_parent_name"].fillna(last["recipient_name"]))
    by_name = named.groupby("name")["federal_action_obligation"].sum()
    main_cat = named.groupby(["name", "category"])["federal_action_obligation"].sum().reset_index().sort_values(
        "federal_action_obligation").groupby("name")["category"].last()
    top = by_name.sort_values(ascending=False).head(10)
    top_rows = [{"name": k, "share": r4(v / by_sup[by_sup > 0].sum()), "category": main_cat[k]} for k, v in top.items()]
    rec = d[d["fy"].isin(RECENT)]
    tot = rec["federal_action_obligation"].sum()
    cats = []
    for cat, g in rec.groupby("category"):
        sup = g.groupby("supplier")["federal_action_obligation"].sum()
        sup = sup[sup > 0]
        cats.append({"category": cat, "share": r4(g["federal_action_obligation"].sum() / tot), "suppliers": int(len(sup)),
                     "hhi": r4(S.hhi(sup)), "top1": r4(sup.max() / sup.sum()), "top5": r4(sup.nlargest(5).sum() / sup.sum())})
    cats.sort(key=lambda r: -r["share"])
    return {"years": years, "lorenz_fy": int(d["fy"].max()), "lorenz": lor, "top_suppliers": top_rows,
            "categories": cats[:14], "categories_rest": r4(sum(c["share"] for c in cats[14:])),
            "recent": [min(RECENT), max(RECENT)]}


def competition(n: pd.DataFrame) -> dict:
    code = n["extent_competed_code"]
    cls = np.select([code.isin(S.COMPETED), code.isin(S.NOT_COMPETED)], ["competed", "not_competed"], "other")
    n = n.assign(cls=cls)
    years = []
    for fy, g in n.groupby("fy"):
        comp = g[(g["cls"] == "competed") & g["offers"].notna()]
        usd = g.groupby("cls")["federal_action_obligation"].sum() / g["federal_action_obligation"].sum()
        years.append({"fy": int(fy), "awards": int(len(g)), "not_competed": share(g["cls"] == "not_competed"),
                      "not_competed_usd": r4(usd.get("not_competed", 0.0)), "one_offer": share(comp["offers"] == 1),
                      "one_offer_usd": r4(comp.loc[comp["offers"] == 1, "federal_action_obligation"].sum() /
                                          comp["federal_action_obligation"].sum())})
    rec = n[n["fy"].isin(RECENT) & (n["cls"] == "competed") & n["offers"].notna()]
    cats = []
    for cat, g in rec.groupby("category"):
        if len(g) >= 500:
            cats.append({"category": cat, "awards": int(len(g)), "one_offer": share(g["offers"] == 1),
                         "median_offers": r4(g["offers"].median())})
    cats.sort(key=lambda r: -r["one_offer"]["p"])
    return {"years": years, "categories": cats}


def threshold(n: pd.DataFrame, peak: pd.Series) -> dict:
    periods = {"before": n[n["date"] < PRE_END], "after": n[n["fy"] >= POST_FY]}
    est = {}
    for p, g in periods.items():
        for k, t in enumerate(THRESHOLDS):
            r = S.bunching_ci(g["federal_action_obligation"].values, t, n_boot=300, seed=SEED + k, **BUNCH)
            est[f"{p}_{t}"] = {"B": r4(r["B"]), "M": r4(r["M"]), "b": r4(r["b"]), "excess_share": r4(r["excess_share"]),
                               "ci": {k2: [r4(a) for a in v2] for k2, v2 in r["ci"].items()}, "n": r["n"],
                               "edges": r["edges"], "counts": r["counts"], "fit": [r4(x) for x in r["fit"]]}
    own = n[(n["fy"] >= POST_FY) & n["own_funds"]]
    r = S.bunching_ci(own["federal_action_obligation"].values, 250_000, n_boot=300, seed=SEED + 9, **BUNCH)
    est["after_250000_own_funds"] = {"B": r4(r["B"]), "b": r4(r["b"]), "n": r["n"], "excess_share": r4(r["excess_share"]),
                                     "ci": {k2: [r4(a) for a in v2] for k2, v2 in r["ci"].items()}}
    placebo = {}
    for p, g in periods.items():
        placebo[p] = [{"t": t, "b": r4(S.bunching(g["federal_action_obligation"].values, t, **BUNCH)["b"]),
                       "B": r4(S.bunching(g["federal_action_obligation"].values, t, **BUNCH)["B"])} for t in PLACEBOS]
    series = []
    for fy, g in n.groupby("fy"):
        row = {"fy": int(fy)}
        for t in THRESHOLDS:
            x = g["federal_action_obligation"]
            lo = int(((x > t - NEAR) & (x <= t)).sum())
            hi = int(((x > t) & (x <= t + NEAR)).sum())
            row[str(t)] = {"below": lo, "above": hi, "p": r4(lo / (lo + hi)), "ci": wilson(lo, lo + hi)}
        series.append(row)
    # Awards either side of the new SAT, after the change, base years with at least two years of follow-up.
    a = periods["after"]
    a = a[a["fy"] <= 2023]
    sides = {}
    for name, (lo, hi) in {"below": (240_000, 250_000), "above": (250_000, 260_000)}.items():
        g = a[(a["federal_action_obligation"] > lo) & (a["federal_action_obligation"] <= hi)]
        comp = g[g["extent_competed_code"].isin(S.COMPETED) & g["offers"].notna()]
        top = g["contract_award_unique_key"].map(peak)
        sides[name] = {"awards": int(len(g)), "simplified": share(g["solicitation_procedures_code"] == "SP1"),
                       "one_offer": share(comp["offers"] == 1),
                       "grew10": share(top > 1.1 * g["federal_action_obligation"])}
    return {"estimates": est, "placebo": placebo, "series": series, "sides": sides, "settings": BUNCH | {"near": NEAR}}


def year_end(d: pd.DataFrame, n: pd.DataFrame) -> dict:
    d = d.assign(week=S.weeks_from_end(d["days_left"]))
    prof = d.groupby(["fy", "week"])["federal_action_obligation"].sum().unstack(0)
    prof = prof / prof.sum()
    weeks = [{"week": int(w), "mean": r4(prof.loc[w].mean()), "min": r4(prof.loc[w].min()), "max": r4(prof.loc[w].max())}
             for w in prof.index]
    years = []
    for fy, g in d.groupby("fy"):
        ndays = int((pd.Timestamp(f"{fy}-09-30") - pd.Timestamp(f"{fy - 1}-10-01")).days + 1)
        gn = n[n["fy"] == fy]
        w = prof[fy]
        years.append({"fy": int(fy), "ratio": r4(S.last_week_ratio(g["federal_action_obligation"], g["days_left"], ndays)),
                      "ratio_new": r4(S.last_week_ratio(gn["federal_action_obligation"], gn["days_left"], ndays)),
                      "last_week": r4(w.loc[0]), "september": r4(g.loc[g["days_left"] < 30, "federal_action_obligation"].sum() /
                                                               g["federal_action_obligation"].sum()),
                      "peak_week": int(w.idxmax()), "peak_share": r4(w.max()),
                      "ratio_own_funds": r4(S.last_week_ratio(g.loc[g["own_funds"], "federal_action_obligation"],
                                                              g.loc[g["own_funds"], "days_left"], ndays)),
                      "other_funds": r4(g.loc[~g["own_funds"], "federal_action_obligation"].sum() / g["federal_action_obligation"].sum())})
    code = n["extent_competed_code"]
    sides = {}
    for name, m in {"last30": n["days_left"] < 30, "rest": n["days_left"] >= 30}.items():
        g = n[m]
        comp = g[g["extent_competed_code"].isin(S.COMPETED) & g["offers"].notna()]
        sides[name] = {"awards": int(len(g)), "not_competed": share(g["extent_competed_code"].isin(S.NOT_COMPETED)),
                       "not_competed_usd": r4(g.loc[code[m].isin(S.NOT_COMPETED), "federal_action_obligation"].sum() /
                                              g["federal_action_obligation"].sum()),
                       "one_offer": share(comp["offers"] == 1), "median_award": r4(g["federal_action_obligation"].median())}
    return {"weeks": weeks, "years": years, "sides": sides,
            "benchmark": {"ratio": 4.9, "last_week": 0.087, "source": "Liebman e Mahoney (2017), contratos federais 2004–2009"}}


def main() -> None:
    raw = load()
    d = S.prepare(raw)
    n = S.new_awards(d).drop_duplicates("contract_award_unique_key").copy()
    o = d.sort_values(["contract_award_unique_key", "date", "modification_number"])
    peak = o.assign(cum=o.groupby("contract_award_unique_key")["federal_action_obligation"].cumsum()).groupby(
        "contract_award_unique_key")["cum"].max()
    data = {"p089": {"rows": {"transactions": int(len(raw)), "idv_dropped": int(raw["award_type"].isna().sum()),
                              "award_transactions": int(len(d)), "new_awards": int(len(n)),
                              "obligated": r4(d["federal_action_obligation"].sum()),
                              "other_funds": r4(d.loc[~d["own_funds"], "federal_action_obligation"].sum() /
                                                d["federal_action_obligation"].sum()),
                              "fy": [int(d["fy"].min()), int(d["fy"].max())]},
                     "map": spend_map(d), "competition": competition(n), "threshold": threshold(n, peak),
                     "year_end": year_end(d, n)},
            "versions": {"numpy": np.__version__, "pandas": pd.__version__, "pyarrow": pyarrow.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
