"""Phase 9v: the purchase-to-pay process of a real manufacturer (#006), BPI Challenge 2019 event log (CC BY 4.0).
Time from order to goods receipt, invoice and payment (Kaplan-Meier, censored at the extraction), by spend area; breaches
of the three-way match; what holds a payment after the invoice (supplier and month fixed effects); who explains the
delivery time (variance components); and an out-of-time model of which items arrive more than 30 days after the order
(fitted on February-June 2018, tested on August-November 2018). Writes site/data/p2p-9v.json.

    python scripts/fetch_bpi2019.py
    python scripts/build_p2p_9v.py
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

from credit import scoring as SC  # noqa: E402
from p2p import log as L  # noqa: E402
from p2p import process as P  # noqa: E402

RAW = ROOT / "data" / "external" / "bpi2019"
XES = RAW / "BPI_Challenge_2019.xes"
MANIFEST = ROOT / "data" / "bpi2019" / "manifest.json"
OUT = ROOT / "site" / "data" / "p2p-9v.json"
END = pd.Timestamp("2019-01-17 23:59:59")      # last full day of activity; the few later events are ignored
LATE = 30
TRAIN, TEST = (2, 6), (8, 11)                  # months of 2018; January only warms up the supplier history
HORIZONS = [7, 14, 30, 60, 90, 120]
SEED, REPS = 6, 300
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 6))  # noqa: E731


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    cache = RAW / "cases.parquet", RAW / "events.parquet"
    if not all(p.exists() for p in cache):
        c, e = L.read_xes(XES)
        c.to_parquet(cache[0])
        e.astype({"activity": "category", "user": "category"}).to_parquet(cache[1])
    c, e = pd.read_parquet(cache[0]), pd.read_parquet(cache[1])
    want = json.loads(MANIFEST.read_text(encoding="utf-8"))["expected"]
    got = {"items": len(c), "purchase_documents": c["po"].nunique(), "events": len(e), "activities": e["activity"].nunique()}
    if got != want:
        raise SystemExit(f"counts differ from the publisher's: {got} != {want}")
    return c, e


def times(d: pd.DataFrame) -> dict:
    out = {}
    for k in ("received", "invoiced", "paid"):
        t, s = P.durations(d, k, END)
        out[k] = {"q25": r4(P.km_quantile(t, s, .25)), "median": r4(P.km_quantile(t, s, .5)), "q75": r4(P.km_quantile(t, s, .75)),
                  "q90": r4(P.km_quantile(t, s, .9)), "by": {str(h): r4(1 - v) for h, v in zip(HORIZONS, P.km(t, s, HORIZONS))}}
    return out


def areas(d: pd.DataFrame, breaches: dict, touch: np.ndarray) -> list[dict]:
    rows = []
    for a, g in d.groupby("area"):
        if len(g) < 500 or not a:
            continue
        i = g.index.values
        tm = times(g)
        rows.append({"area": a, "items": len(g), "vendors": int(g["vendor"].nunique()), "value": r4(g["value"].sum()),
                     "received": tm["received"]["median"], "received_q90": tm["received"]["q90"], "paid": tm["paid"]["median"],
                     "no_rework": r4(touch[i].mean()), "invoice_before_order": r4(breaches["invoice_before_order"][i].mean()),
                     "same_person": r4(breaches["same_person"][i].mean())})
    return sorted(rows, key=lambda r: -r["items"])


def holds(d: pd.DataFrame) -> dict:
    """Days from first invoice to payment against what had already happened when the invoice was recorded."""
    m = d["invoiced"].notna() & (d["invoiced"] < "2018-10-01")
    g = d[m & d["paid"].notna() & (d["paid"] >= d["invoiced"])]
    y = ((g["paid"] - g["invoiced"]) / pd.Timedelta(days=1)).values
    X = {"Preço alterado antes da fatura": g["price_change"] < g["invoiced"],
         "Quantidade alterada antes da fatura": g["qty_change"] < g["invoiced"],
         "Fatura registrada antes do recebimento": g["received"].isna() | (g["received"] > g["invoiced"]),
         "Valor do item 10 vezes maior": np.log10(g["value"].clip(lower=1))}
    A = np.column_stack([v.astype(float) for v in X.values()])
    b, se = P.fe_ols(y, A, [g["vendor"].values, g["invoiced"].dt.month.values], g["vendor"].values)
    return {"n": len(g), "vendors": int(g["vendor"].nunique()), "unpaid_share": r4(1 - d.loc[m, "paid"].notna().mean()),
            "median_days": r4(np.median(y)),
            "effects": [{"label": k, "days": r4(b[j]), "lo": r4(b[j] - 1.96 * se[j]), "hi": r4(b[j] + 1.96 * se[j]),
                         "share": r4(A[:, j].mean()) if j < 3 else None,
                         "raw": r4(np.median(y[A[:, j] == 1]) - np.median(y[A[:, j] == 0])) if j < 3 else None}
                        for j, k in enumerate(X)]}


def components(d: pd.DataFrame) -> list[dict]:
    g = d[d["received"].notna() & (d["created"] < "2018-10-01")]
    y = np.log1p(np.maximum((g["received"] - g["created"]) / pd.Timedelta(days=1), 0)).values
    names = {"po": "Pedido", "vendor": "Fornecedor", "creator": "Comprador (usuário)", "subarea": "Subárea de gasto", "area": "Área de gasto"}
    return [{"level": v, "groups": int(g[k].nunique()), "icc": r4(P.icc(y, g[k].values))} for k, v in names.items()]


def late_model(d: pd.DataFrame) -> dict:
    known = ~(d["deleted"].notna() & d["received"].isna())
    y = (~((d["received"] - d["created"]) <= pd.Timedelta(days=LATE))).astype(int).values
    month = d["created"].dt.month
    tr, te = (known & month.between(*TRAIN)).values, (known & month.between(*TEST)).values
    top = list(d.loc[tr, "area"].value_counts().head(8).index)
    ref, top = top[0], top[1:]
    hist = P.history(d, LATE)
    X = P.design(d, hist, top)
    fit = sm.Logit(y[tr], sm.add_constant(X[tr])).fit(disp=0, cov_type="cluster",
                                                     cov_kwds={"groups": pd.factorize(d.loc[tr, "vendor"])[0]})
    hgb = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, min_samples_leaf=100, random_state=SEED).fit(X[tr], y[tr])
    p = {"history": hist.loc[te, "vendor_late"].values, "logit": np.asarray(fit.predict(sm.add_constant(X[te]))),
         "trees": hgb.predict_proba(X[te])[:, 1]}
    yt = y[te]
    g = np.unique(d.loc[te, "vendor"].values, return_inverse=True)[1]
    rng = np.random.default_rng(SEED)
    draws = []
    for _ in range(REPS):                       # resample suppliers, not items: items of one supplier move together
        w = np.bincount(rng.integers(0, g.max() + 1, g.max() + 1), minlength=g.max() + 1)[g]
        draws.append([P.auc(yt, s, w) for s in p.values()])
    draws = np.array(draws)
    ci = lambda v: [r4(q) for q in np.quantile(v, [.025, .975])]  # noqa: E731
    base = np.full(len(yt), y[tr].mean())
    models = {}
    for j, (k, s) in enumerate(p.items()):
        o = np.argsort(-s, kind="stable")[: int(round(.1 * len(s)))]
        c = SC.calibration_line(yt, s)
        models[k] = {"auc": r4(P.auc(yt, s)), "auc_ci": ci(draws[:, j]), "brier": r4(np.mean((s - yt) ** 2)),
                     "top10_share": r4(yt[o].sum() / yt.sum()), "top10_rate": r4(yt[o].mean()),
                     "intercept": r4(c["intercept"]), "slope": r4(c["slope"])}
    new = hist.loc[te, "vendor_n"].values == 0
    ors = fit.conf_int()
    keep = [k for k in P.FEATURES if k in fit.params.index]
    return {"late_days": LATE, "train": {"n": int(tr.sum()), "rate": r4(y[tr].mean())}, "test": {"n": int(te.sum()), "rate": r4(yt.mean()),
            "vendors": int(g.max() + 1), "new_vendor_items": int(new.sum())}, "models": models, "brier_base": r4(np.mean((base - yt) ** 2)),
            "logit_minus_history": {"diff": r4(models["logit"]["auc"] - models["history"]["auc"]), "ci": ci(draws[:, 1] - draws[:, 0])},
            "trees_minus_logit": {"diff": r4(models["trees"]["auc"] - models["logit"]["auc"]), "ci": ci(draws[:, 2] - draws[:, 1])},
            "auc_new_vendors": r4(P.auc(yt[new], p["logit"][new])), "reference_area": ref,
            "odds_ratios": [{"feature": k, "or": r4(np.exp(fit.params[k])), "lo": r4(np.exp(ors.loc[k, 0])), "hi": r4(np.exp(ors.loc[k, 1]))} for k in keep]}


def main() -> None:
    cases, events = load()
    v = P.variants(events)
    full = P.milestones(cases, events)
    d = full[full["category"].str.startswith("3-way") & (full["created"].dt.year == 2018) & (full["value"] > 0)].reset_index(drop=True)
    br = P.compliance(d)
    rework = {k: d[k].notna().values for k in P.REWORK}
    touch = ~np.any(list(rework.values()), axis=0)
    grid = np.unique(np.r_[0, np.arange(1, 31), np.arange(32, 181, 3)])
    curves = {"days": [int(x) for x in grid]}
    for k in ("received", "invoiced", "paid"):
        t, s = P.durations(d, k, END)
        curves[k] = [r4(1 - x) for x in P.km(t, s, grid)]
    vv = d.groupby("vendor")["value"].sum().sort_values(ascending=False)
    data = {"p006": {
        "rows": {"log_items": len(full), "log_events": len(events), "log_documents": int(full["po"].nunique()), "variants": len(v),
                 "variants_once": int((v == 1).sum()), "top5_share": r4(v.head(5).sum() / v.sum()), "items": len(d),
                 "documents": int(d["po"].nunique()), "vendors": int(d["vendor"].nunique()), "value": r4(d["value"].sum()),
                 "end": str(END.date()), "deleted": int(d["deleted"].notna().sum()),
                 "top10_vendor_value": r4(vv.head(10).sum() / vv.sum())},
        "times": times(d), "curves": curves, "areas": areas(d, br, touch),
        "breaches": {k: {"items": int(m.sum()), "share": r4(m.mean()), "value": r4(d.loc[m, "value"].sum())} for k, m in br.items()},
        "rework": {**{k: r4(m.mean()) for k, m in rework.items()}, "none": r4(touch.mean()), "unblocked": r4(d["unblocked"].notna().mean())},
        "holds": holds(d), "components": components(d), "late": late_model(d),
        "versions": {"pandas": pd.__version__, "numpy": np.__version__, "statsmodels": statsmodels.__version__, "scikit-learn": sklearn.__version__}}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    m = data["p006"]["late"]["models"]
    print(f"items {len(d)}; variants {len(v)}; AUC " + ", ".join(f"{k} {x['auc']} {x['auc_ci']}" for k, x in m.items())
          + f"; wrote {OUT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
