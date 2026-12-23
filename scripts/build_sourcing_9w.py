"""Phase 9w: how Brazilian cities buy imported auto parts (#007), Comex Stat municipal base 2015-2025 (MDIC/Secex).
Purchase frequency, concentration of origins (HHI), China's rise split into within and between lines, how long a
sourcing relationship lasts (Kaplan-Meier), concentration against next-year regularity (fixed effects) and an
out-of-time model of which relationships stop (fitted at January 2017-2022, tested at January 2023-2025).
Writes site/data/sourcing-9w.json.

    python scripts/fetch_comexstat.py          # verifies the versioned table
    python scripts/build_sourcing_9w.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
import statsmodels
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from autoparts import sourcing as A  # noqa: E402
from credit import scoring as SC  # noqa: E402
from p2p import process as P  # noqa: E402

DATA = ROOT / "data" / "comexstat"
OUT = ROOT / "site" / "data" / "sourcing-9w.json"
Y0, Y1 = 2015, 2025
TRAIN, TEST = [24, 36, 48, 60, 72, 84], [96, 108, 120]   # months since January 2015
SEED, REPS = 7, 500
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 6))  # noqa: E731
ci = lambda v: [r4(q) for q in np.quantile(v, [.025, .975])]  # noqa: E731


def years(t: pd.DataFrame, L: pd.DataFrame) -> list[dict]:
    out = []
    for y, d in L.groupby("year"):
        v = d["value"]
        n = t[t["year"] == y].groupby("country")["fob_usd"].sum()
        out.append({"year": int(y), "value": r4(v.sum()), "cities": int(d["city"].nunique()), "lines": len(d),
                    "china": r4(n.get("China", 0) / n.sum()), "hhi_country": r4(A.hhi(n)), "hhi_lines": r4(A.wmean(d["hhi"], v)),
                    "dependent_value": r4(v[d["top_share"] > .8].sum() / v.sum()), "every_month_lines": r4((d["months"] == 12).mean()),
                    "every_month_value": r4(v[d["months"] == 12].sum() / v.sum()), "single_origin_lines": r4((d["origins"] == 1).mean())})
    return out


def headings(t: pd.DataFrame, L: pd.DataFrame, names: dict) -> list[dict]:
    out = []
    for h, name in names.items():
        g, l1 = t[t["heading"] == h], L[(L["heading"] == h) & (L["year"] == Y1)]
        c = g[g["year"] == Y1].groupby("country")["fob_usd"].sum()
        out.append({"heading": h, "name": name, "value": r4(c.sum()), "top": c.idxmax(), "top_share": r4(c.max() / c.sum()),
                    "hhi_country": r4(A.hhi(c)), "hhi_lines": r4(A.wmean(l1["hhi"], l1["value"])),
                    "china": {k: r4(v) for k, v in A.shift_share(g, "China", Y0, Y1).items()}})
    return sorted(out, key=lambda r: -r["value"])


def cities(t: pd.DataFrame) -> list[dict]:
    d = t[t["year"] == Y1]
    tot = d.groupby("city")["fob_usd"].sum().sort_values(ascending=False)
    out = []
    for c, v in tot.head(12).items():
        g = d[d["city"] == c]
        o = g.groupby("country")["fob_usd"].sum()
        old = t[(t["city"] == c) & (t["year"] == Y0)].groupby("country")["fob_usd"].sum()
        out.append({"city": c, "value": r4(v), "share": r4(v / tot.sum()), "origins": len(o), "hhi": r4(A.hhi(o)),
                    "hhi_first": r4(A.hhi(old)) if len(old) else None, "top": o.idxmax(), "top_share": r4(o.max() / v)})
    return out


def survival(t: pd.DataFrame) -> dict:
    s = A.spells(t)
    s = s[~s["left"]]
    first = s.sort_values("start").drop_duplicates(A.REL)
    grid = [1, 2, 3, 6, 9, 12, 18, 24, 36, 48, 60, 72, 84, 96]
    out = {"months": grid, "spells": len(s), "relationships": len(first), "one_month": r4((s["months"] == 1).mean())}
    # the first purchase is known on day one, so it can split the curves; total value could not
    first_value = t.merge(s[[*A.REL, "start"]], left_on=[*A.REL, "m"], right_on=[*A.REL, "start"]).groupby([*A.REL, "start"])["fob_usd"].sum()
    s = s.merge(first_value.rename("first").reset_index(), on=[*A.REL, "start"])
    groups = {"all": s, "small": s[s["first"] < 1_000], "medium": s[(s["first"] >= 1_000) & (s["first"] < 50_000)], "large": s[s["first"] >= 50_000]}
    out["curves"] = {k: [r4(x) for x in P.km(g["duration"].values, g["over"].values, grid)] for k, g in groups.items()}
    out["n"] = {k: len(g) for k, g in groups.items()}
    return out


def regularity(t: pd.DataFrame, L: pd.DataFrame) -> dict:
    d = A.stability(t, L)
    X = np.column_stack([d["hhi"], np.log10(d["value"])])
    hy, ln = (d["heading"] + d["year"].astype(str)).values, (d["city"] + d["heading"]).values
    out = {"n": len(d), "lines": len(np.unique(ln)), "median_cv": r4(d["cv_next"].median())}
    for k, fe in {"between": [hy], "within": [hy, ln]}.items():
        b, se = P.fe_ols(d["cv_next"], X, fe, d["city"].values)
        out[k] = [r4(b[0]), r4(b[0] - 1.96 * se[0]), r4(b[0] + 1.96 * se[0])]
    return out


def breaks(t: pd.DataFrame) -> dict:
    d = A.panel(t, TRAIN + TEST)
    tr, te = d["cut"].isin(TRAIN).values, d["cut"].isin(TEST).values
    X, y = d[A.FEATURES].astype(float), d["lost"].astype(int).values
    X = X.assign(china=(d["country"] == "China").astype(float))
    mu, sd = X[tr].mean(), X[tr].std()
    fit = sm.Logit(y[tr], sm.add_constant((X[tr] - mu) / sd)).fit(disp=0, cov_type="cluster", cov_kwds={"groups": pd.factorize(d.loc[tr, "city"])[0]})
    freq = sm.Logit(y[tr], sm.add_constant(X.loc[tr, ["months"]])).fit(disp=0)
    hgb = HistGradientBoostingClassifier(max_iter=200, learning_rate=.05, min_samples_leaf=100, random_state=SEED).fit(X[tr], y[tr])
    p = {"frequency": np.asarray(freq.predict(sm.add_constant(X.loc[te, ["months"]]))),
         "logit": np.asarray(fit.predict(sm.add_constant((X[te] - mu) / sd))), "trees": hgb.predict_proba(X[te])[:, 1]}
    yt, g = y[te], np.unique(d.loc[te, "city"].values, return_inverse=True)[1]
    rng, draws = np.random.default_rng(SEED), []
    for _ in range(REPS):                       # resample whole cities
        w = np.bincount(rng.integers(0, g.max() + 1, g.max() + 1), minlength=g.max() + 1)[g]
        draws.append([P.auc(yt, s, w) for s in p.values()])
    draws, models = np.array(draws), {}
    for j, (k, s) in enumerate(p.items()):
        o, c = np.argsort(-s, kind="stable")[: int(round(.1 * len(s)))], SC.calibration_line(yt, s)
        models[k] = {"auc": r4(P.auc(yt, s)), "auc_ci": ci(draws[:, j]), "brier": r4(np.mean((s - yt) ** 2)), "top10_share": r4(yt[o].sum() / yt.sum()),
                     "top10_rate": r4(yt[o].mean()), "intercept": r4(c["intercept"]), "slope": r4(c["slope"])}
    K = fit.conf_int()
    diff = lambda a, b: {"diff": r4(models[a]["auc"] - models[b]["auc"]), "ci": ci(draws[:, list(p).index(a)] - draws[:, list(p).index(b)])}  # noqa: E731
    lost_value = d.loc[te & (y == 1), "value"].sum() / d.loc[te, "value"].sum()
    return {"train": {"n": int(tr.sum()), "rate": r4(y[tr].mean())}, "test": {"n": int(te.sum()), "rate": r4(yt.mean()), "cities": int(g.max() + 1), "lost_value": r4(lost_value)},
            "models": models, "brier_base": r4(np.mean((y[tr].mean() - yt) ** 2)), "logit_minus_frequency": diff("logit", "frequency"), "trees_minus_logit": diff("trees", "logit"),
            "odds_ratios": [{"feature": k, "or": r4(np.exp(fit.params[k])), "lo": r4(np.exp(K.loc[k, 0])), "hi": r4(np.exp(K.loc[k, 1]))} for k in X.columns]}


def main() -> None:
    m = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    t = pd.read_csv(DATA / "autoparts-municipal.csv.gz", dtype={"heading": str})
    if len(t) != m["rows"]:
        raise SystemExit("row count differs from the manifest")
    t = A.add_time(t)
    L = A.lines(t)
    top = t[t["year"] == Y1].groupby("country")["fob_usd"].sum().sort_values(ascending=False).head(6).index
    w = t.pivot_table(index="country", columns="year", values="fob_usd", aggfunc="sum").fillna(0)
    w = w / w.sum()
    data = {"p007": {
        "rows": {"records": m["rows"], "cities": int(t["city"].nunique()), "origins": int(t["country"].nunique()), "retrieved": m["retrieved"],
                 "pairs_checked": len(m["fob_usd_municipal_vs_national"]), "pairs_equal": sum(a == b for a, b in m["fob_usd_municipal_vs_national"].values()),
                 "top10_cities": r4(t[t["year"] == Y1].groupby("city")["fob_usd"].sum().nlargest(10).sum() / t.loc[t["year"] == Y1, "fob_usd"].sum())},
        "years": years(t, L), "origins": [{"country": c, "share": [r4(v) for v in w.loc[c]]} for c in top],
        "headings": headings(t, L, m["headings"]), "china": {k: r4(v) for k, v in A.shift_share(t, "China", Y0, Y1).items()},
        "cities": cities(t), "survival": survival(t), "regularity": regularity(t, L), "breaks": breaks(t),
        "versions": {"pandas": pd.__version__, "numpy": np.__version__, "statsmodels": statsmodels.__version__, "scikit-learn": sklearn.__version__}}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print("AUC " + ", ".join(f"{k} {x['auc']} {x['auc_ci']}" for k, x in data["p007"]["breaks"]["models"].items()) + f"; wrote {OUT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
