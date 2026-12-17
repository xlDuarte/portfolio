"""Phase 9q: voluntary quits of US federal shop-floor and technical workers (#034) from OPM's public EHRI release
(employment snapshots of September 30, 2016–2025, and monthly separation actions, October 2016–September 2026).
Rates are measured on cells (occupation group x length of service x age x agency x supervisor x veteran) and modelled
with a Poisson regression with log(headcount) as offset; gradient boosting with Poisson loss is the challenger. Each
fiscal year from 2020 to 2026 is predicted from the three before it. Writes site/data/attrition-9q.json.

    python scripts/fetch_hf.py fetch opm-ehri
    python scripts/build_attrition_9q.py
"""
from __future__ import annotations

import gc
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import sklearn
import statsmodels
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingRegressor
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from attrition import cells as C  # noqa: E402

DATA = ROOT / "data" / "external" / "hf" / "opm-ehri"
OUT = ROOT / "site" / "data" / "attrition-9q.json"
FIRST_FY, LAST_FY = 2017, 2026
NORMAL = (2017, 2024)            # before the 2025 deferred resignation program
TEST_YEARS = range(2020, 2027)
WINDOW = 3
SEED = 34
B = 400
MIN_CELL = 10                    # no published table has a cell with fewer people
GROUP_LABELS = {"shop_floor": "Ofícios industriais (chão de fábrica)", "blue_service": "Ofícios de operação e serviço",
                "it": "Tecnologia da informação (2210)", "eng_tech": "Técnicos de engenharia e eletrônica",
                "other": "Demais ocupações (referência)"}
RR_LABELS = {
    "group_shop_floor": "Ofícios industriais (contra demais ocupações)",
    "group_blue_service": "Ofícios de operação e serviço (contra demais)",
    "group_it": "Tecnologia da informação (contra demais)", "group_eng_tech": "Técnicos de engenharia (contra demais)",
    "los_<1": "Menos de 1 ano de casa (contra 10–20)", "los_1-2": "1 a 2 anos de casa", "los_2-3": "2 a 3 anos de casa",
    "los_3-5": "3 a 5 anos de casa", "los_5-10": "5 a 10 anos de casa", "los_20+": "20 anos ou mais de casa",
    "age_<25": "Menos de 25 anos de idade (contra 35–44)", "age_25-34": "25 a 34 anos de idade",
    "age_45-54": "45 a 54 anos de idade", "age_55+": "55 anos ou mais",
    "agency_dod": "Defesa (contra órgãos civis exceto VA)", "agency_va": "Veteranos (VA)",
    "supervisor": "Supervisor ou chefe", "veteran": "Veterano militar",
}
METHOD_LABELS = {"base": "Taxa geral do ano anterior", "group": "Taxa do grupo no ano anterior",
                 "glm": "Regressão de Poisson", "hgb": "Árvores com gradiente (perda de Poisson)"}
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 6))  # noqa: E731


def build_cells() -> tuple[pd.DataFrame, dict]:
    emp = sorted(glob.glob(str(DATA / "employment" / "*.parquet")))
    sep = sorted(glob.glob(str(DATA / "separations" / "*.parquet")))
    if len(emp) != 10 or len(sep) != 120:
        raise SystemExit("run: python scripts/fetch_hf.py fetch opm-ehri")
    exps, drops = [], {}
    for f in emp:
        fy = int(Path(f).name.split("_")[1][:4]) + 1
        e = pd.read_parquet(f, columns=C.COLUMNS)
        x, drops[f"exposure_{fy}"] = C.exposure(e, fy)
        exps.append(x)
        del e
        gc.collect()
    parts = []
    for f in sep:
        names = pq.read_schema(f).names
        cols = C.COLUMNS + ["separation_category", "personnel_action_effective_date_yyyymm"]
        parts.append(pd.read_parquet(f, columns=cols + (["drp_indicator"] if "drp_indicator" in names else [])))
    s = pd.concat(parts, ignore_index=True)
    del parts
    q, drops["quits"] = C.quits(s)
    drops["separations_rows"] = int(len(s))
    drops["quits_before_fy2017"] = int(q.loc[q["fy"] < FIRST_FY, "quits"].sum())
    q = q[q["fy"].between(FIRST_FY, LAST_FY)]
    exp = pd.concat(exps, ignore_index=True)
    drops["orphan_quits"] = C.orphan_quits(exp, q)
    return C.merge(exp, q), drops


def rate_row(k: int, n: int) -> dict:
    lo, hi = proportion_confint(k, n, method="wilson")
    return {"n": int(n), "quits": int(k), "rate": r4(k / n), "ci": [r4(lo), r4(hi)]}


def by_year(m: pd.DataFrame) -> list[dict]:
    g = m.groupby(["group", "fy"])[["n", "quits", "drp"]].sum().reset_index()
    return [{"group": r.group, "fy": int(r.fy), **rate_row(r.quits, r.n), "drp": int(r.drp)} for r in g.itertuples()]


def los_curve(m: pd.DataFrame) -> list[dict]:
    w = m[m["fy"].between(*NORMAL)]
    g = w.groupby(["group", "los"])[["n", "quits"]].sum().reset_index()
    order = {v: i for i, v in enumerate(C.LOS_LABELS)}
    g = g.sort_values(["group", "los"], key=lambda s: s.map(order) if s.name == "los" else s)
    assert (g["n"] >= MIN_CELL).all()
    return [{"group": r.group, "los": r.los, **rate_row(r.quits, r.n)} for r in g.itertuples()]


def design_with_year(c: pd.DataFrame, interactions: bool, years=None) -> pd.DataFrame:
    X = C.design(c, interactions)
    years = years if years is not None else sorted(c["fy"].unique())[1:]
    for y in years:
        X[f"fy_{y}"] = (c["fy"] == y).astype(float)
    X.insert(0, "const", 1.0)
    return X


def rate_ratios(m: pd.DataFrame) -> tuple[list[dict], float]:
    """Quasi-Poisson (Pearson scale) rate ratios on FY2017–2024, with fiscal-year effects, no interactions."""
    w = m[m["fy"].between(*NORMAL)]
    X = design_with_year(w, interactions=False)
    fit = sm.GLM(w["quits"], X, family=sm.families.Poisson(), offset=np.log(w["n"])).fit(scale="X2")
    ci = fit.conf_int()
    out = [{"feature": k, "label": RR_LABELS[k], "rr": r4(np.exp(fit.params[k])), "lo": r4(np.exp(ci.loc[k, 0])),
            "hi": r4(np.exp(ci.loc[k, 1]))} for k in RR_LABELS]
    return out, float(fit.scale)


def fit_glm(tr: pd.DataFrame):
    X = design_with_year(tr, interactions=True)
    X = X.loc[:, (X != 0).any() & ((X.std() > 0) | (X.columns == "const"))]
    fit = sm.GLM(tr["quits"], X, family=sm.families.Poisson(), offset=np.log(tr["n"])).fit(scale="X2")
    return fit, X.columns


def predictions(m: pd.DataFrame, t: int) -> tuple[pd.DataFrame, dict[str, np.ndarray], float]:
    tr, te, prev = m[m["fy"].between(t - WINDOW, t - 1)], m[m["fy"] == t], m[m["fy"] == t - 1]
    preds = {"base": prev["quits"].sum() / prev["n"].sum() * te["n"].values}
    grp = prev.groupby("group")[["quits", "n"]].sum()
    preds["group"] = te["group"].map(grp["quits"] / grp["n"]).values * te["n"].values
    fit, cols = fit_glm(tr)
    Xte = design_with_year(te, True, years=[t - 1]).reindex(columns=cols, fill_value=0.0)
    Xte["const"] = 1.0
    if f"fy_{t - 1}" in cols:
        Xte[f"fy_{t - 1}"] = 1.0
    preds["glm"] = fit.predict(Xte, offset=np.log(te["n"])).values
    Xtr = C.design(tr, False)
    hgb = HistGradientBoostingRegressor(loss="poisson", max_iter=300, learning_rate=0.05, min_samples_leaf=40,
                                        random_state=SEED)
    hgb.fit(Xtr, tr["quits"] / tr["n"], sample_weight=tr["n"])
    level = prev["quits"].sum() / (hgb.predict(C.design(prev, False)[Xtr.columns]) * prev["n"]).sum()
    preds["hgb"] = hgb.predict(C.design(te, False)[Xtr.columns]) * te["n"].values * level   # same level as the GLM
    return te, preds, float(fit.scale)


def metrics(y, n, mu, base) -> dict:
    return {"deviance_explained": r4(1 - C.poisson_deviance(y, mu) / C.poisson_deviance(y, base)),
            "obs_over_pred": r4(y.sum() / mu.sum()), "capture10": r4(C.capture(y, mu / n, n, 0.10)),
            "capture25": r4(C.capture(y, mu / n, n, 0.25))}


def out_of_time(m: pd.DataFrame) -> tuple[list[dict], dict]:
    rows, keep = [], {}
    for t in TEST_YEARS:
        te, p, scale = predictions(m, t)
        y, n = te["quits"].values.astype(float), te["n"].values.astype(float)
        rows.append({"fy": t, "quits": int(y.sum()), "n": int(n.sum()), "dispersion": r4(scale),
                     "methods": {k: metrics(y, n, v, p["base"]) for k, v in p.items()}})
        keep[t] = (y, n, p)
    rng = np.random.default_rng(SEED)
    years = [t for t in TEST_YEARS if t <= NORMAL[1]]
    diffs = np.empty(B)
    for b in range(B):
        acc = 0.0
        for t in years:
            y, n, p = keep[t]
            i = rng.integers(0, len(y), len(y))
            d0 = C.poisson_deviance(y[i], p["base"][i])
            acc += (C.poisson_deviance(y[i], p["glm"][i]) - C.poisson_deviance(y[i], p["hgb"][i])) / d0
        diffs[b] = acc / len(years)
    mean = lambda k: float(np.mean([r["methods"][k]["deviance_explained"] for r in rows if r["fy"] <= NORMAL[1]]))  # noqa: E731
    summary = {"years": years, "glm": r4(mean("glm")), "hgb": r4(mean("hgb")), "hgb_minus_glm": r4(mean("hgb") - mean("glm")),
               "hgb_minus_glm_ci": [r4(np.quantile(diffs, 0.025)), r4(np.quantile(diffs, 0.975))],
               "capture10_glm": r4(float(np.mean([r["methods"]["glm"]["capture10"] for r in rows if r["fy"] <= NORMAL[1]]))),
               "obs_over_pred_range": [r4(min(r["methods"]["glm"]["obs_over_pred"] for r in rows if r["fy"] <= NORMAL[1])),
                                       r4(max(r["methods"]["glm"]["obs_over_pred"] for r in rows if r["fy"] <= NORMAL[1]))]}
    return rows, summary


def drp_2025(m: pd.DataFrame) -> list[dict]:
    out = []
    for g in C.GROUPS:
        a, b = m[(m["group"] == g) & (m["fy"] == 2024)], m[(m["group"] == g) & (m["fy"] == 2025)]
        n25, q25, d25 = int(b["n"].sum()), int(b["quits"].sum()), int(b["drp"].sum())
        out.append({"group": g, "rate_2024": r4(a["quits"].sum() / a["n"].sum()), "n_2025": n25,
                    "rate_2025": r4(q25 / n25), "drp_rate": r4(d25 / n25), "other_rate": r4((q25 - d25) / n25),
                    "drp_share": r4(d25 / q25)})
    return out


def top_profile(m: pd.DataFrame, t: int = 2024) -> dict:
    """Who sits in the 10 % of headcount with the highest predicted rate in a normal test year."""
    te, p, _ = predictions(m, t)
    rate = p["glm"] / te["n"].values
    o = np.argsort(-rate, kind="stable")
    n = te["n"].values[o]
    cut = np.searchsorted(np.cumsum(n), 0.10 * n.sum()) + 1
    top = te.iloc[o[:cut]]
    share = lambda col, val: r4(top.loc[top[col] == val, "n"].sum() / top["n"].sum())  # noqa: E731
    los3 = r4(top.loc[top["los"].isin(["<1", "1-2", "2-3"]), "n"].sum() / top["n"].sum())
    young = r4(top.loc[top["age"].isin(["<25", "25-34"]), "n"].sum() / top["n"].sum())
    return {"fy": t, "people": int(top["n"].sum()), "quits": int(top["quits"].sum()),
            "share_quits": r4(top["quits"].sum() / te["quits"].sum()), "pred_rate": r4(p["glm"][o[:cut]].sum() / top["n"].sum()),
            "obs_rate": r4(top["quits"].sum() / top["n"].sum()), "los_under3": los3, "age_under35": young,
            "groups": {g: share("group", g) for g in C.GROUPS}}


def main() -> None:
    m, drops = build_cells()
    rr, scale = rate_ratios(m)
    oot, summary = out_of_time(m)
    tot = m.groupby("fy")[["n", "quits", "drp"]].sum()
    data = {"p034": {
        "rows": {"cells": int(len(m)), "fy_first": FIRST_FY, "fy_last": LAST_FY,
                 "person_years": int(tot["n"].sum()), "quits": int(tot["quits"].sum()), "drp_quits": int(tot["drp"].sum()),
                 "by_fy": [{"fy": int(f), "n": int(r.n), "quits": int(r.quits), "drp": int(r.drp)} for f, r in tot.iterrows()],
                 "drops": drops, "min_published_cell": MIN_CELL},
        "groups": GROUP_LABELS, "methods": METHOD_LABELS,
        "by_year": by_year(m), "los_curve": los_curve(m), "rate_ratios": rr, "rr_dispersion": r4(scale),
        "drp_2025": drp_2025(m), "out_of_time": oot, "oot_summary": summary, "top_2024": top_profile(m),
        "versions": {"pandas": pd.__version__, "numpy": np.__version__, "statsmodels": statsmodels.__version__,
                     "scikit-learn": sklearn.__version__},
    }}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    s = data["p034"]
    print(f"cells {len(m)}; person-years {s['rows']['person_years']}; quits {s['rows']['quits']}; "
          f"glm {summary['glm']} hgb {summary['hgb']} diff {summary['hgb_minus_glm_ci']}; wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
