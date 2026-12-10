"""Phase 9g: delivery lead time and promise dates (#030) on the Olist orders (CC BY-NC-SA 4.0, fetch-only; the site
publishes only aggregates). Quantile gradient boosting, one-sided conformal bounds (split, rolling, adaptive,
group-conditional) and the on-time vs promise-length frontier against Olist's own estimated dates.
Writes site/data/eta-9g.json.

    python scripts/fetch_hf.py fetch olist
    python scripts/build_eta_9g.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eta import conformal as C  # noqa: E402
from eta import orders as O  # noqa: E402

OUT = ROOT / "site" / "data" / "eta-9g.json"
TRAIN = ("2017-01-01", "2018-01-01")
CALIB = ("2018-01-01", "2018-03-01")
TEST = ("2018-03-01", "2018-09-01")
ALPHA = 0.05            # coverage target 95 % for the conformal comparison
GAMMA = 0.005           # adaptive conformal step, fixed before looking at the test window
WINDOW = 2000           # rolling window of the most recent delivered orders
RATES = [0.85, 0.90, 0.929, 0.95, 0.97]
SEED = 30


def r4(v):
    if isinstance(v, dict):
        return {k: r4(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [r4(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return None if not np.isfinite(v) else float(round(float(v), 4))
    if isinstance(v, (np.integer,)):
        return int(v)
    return v


def window(d, a, b):
    t = d["order_purchase_timestamp"]
    return ((t >= pd.Timestamp(a)) & (t < pd.Timestamp(b))).to_numpy()


def days(s: pd.Series) -> np.ndarray:
    return (s - pd.Timestamp("2017-01-01")).dt.total_seconds().to_numpy() / 86400


def main() -> None:
    d, log = O.load()
    tr, ca, te = (window(d, *w) for w in (TRAIN, CALIB, TEST))
    prior = float(np.log1p(d.loc[tr, "lead"]).mean())
    d = O.add_seller_history(d, prior)
    Xtr, cats = O.design(d[tr])
    Xca, _ = O.design(d[ca], cats)
    Xte, _ = O.design(d[te], cats)
    catmask = [c in O.CAT for c in Xtr.columns]
    y = d["lead"].to_numpy()
    ly = np.log1p(y)

    def fit(q):
        return HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=400, learning_rate=0.05,
                                             categorical_features=catmask, random_state=SEED).fit(Xtr, ly[tr])

    m90, m50 = fit(0.9), fit(0.5)
    b_ca, b_te = np.expm1(m90.predict(Xca)), np.expm1(m90.predict(Xte))
    med_te = np.expm1(m50.predict(Xte))
    y_te, y_ca = y[te], y[ca]
    s_ca = y_ca - b_ca
    dt = d[te].reset_index(drop=True)
    # Olist's estimate is a calendar date: on time means delivered by the end of that day
    olist = (dt["order_estimated_delivery_date"] + pd.Timedelta(days=1) - dt["order_purchase_timestamp"]).dt.total_seconds().to_numpy() / 86400
    week = dt["order_purchase_timestamp"].dt.to_period("W").astype(str).to_numpy()
    month = dt["order_purchase_timestamp"].dt.to_period("M").astype(str).to_numpy()
    region = dt["cust_region"].to_numpy()

    # ---- frontier: Olist's dates vs the model's 90 % quantile, both shifted by a constant
    front = {"olist": [], "model": []}
    for rate in np.round(np.arange(0.70, 0.991, 0.01), 3):
        front["olist"].append({"rate": rate, "mean": C.promise_for_rate(y_te, olist, rate)[1]})
        front["model"].append({"rate": rate, "mean": C.promise_for_rate(y_te, b_te, rate)[1]})
    gaps = {str(r): C.frontier_gap(y_te, olist, b_te, r, week) for r in RATES}
    gap_median = C.frontier_gap(y_te, olist, med_te, 0.929, week, B=500)

    # ---- conformal bounds at 95 %
    P, D = days(d["order_purchase_timestamp"]), days(d["order_delivered_customer_date"])
    hist = list(zip(D[ca], s_ca))
    bounds = {
        "split": C.split_bound(b_te, s_ca, ALPHA),
        "mondrian": C.mondrian_bound(b_te, region, s_ca, d.loc[ca, "cust_region"].to_numpy(), ALPHA),
        "rolling": C.aci_stream(P[te], D[te], b_te, y_te, hist, ALPHA, 0.0, WINDOW)["bound"],
    }
    # original ACI: calibration scores fixed, only α_t moves; step fixed before looking at the test window
    aci = C.aci_stream(P[te], D[te], b_te, y_te, hist, ALPHA, GAMMA, len(hist), update_scores=False)
    bounds["aci"] = aci["bound"]
    names = {"split": "fixo (calibrado em jan–fev)", "mondrian": "fixo por região",
             "rolling": f"janela móvel ({WINDOW:,} entregas mais recentes)".replace(",", "."),
             "aci": f"adaptativo (ACI), passo {GAMMA}".replace(".", ",")}
    # sensitivity to the step, computed after seeing the main result (post hoc)
    sens = []
    for g in (0.005, 0.002, 0.0005, 0.0001):
        for upd in (False, True):
            r = C.aci_stream(P[te], D[te], b_te, y_te, hist, ALPHA, g, WINDOW if upd else len(hist), update_scores=upd)
            sens.append({"gamma": g, "scores": "janela móvel" if upd else "calibração fixa",
                         "coverage": float(np.mean(y_te <= r["bound"])), "mean_bound": float(np.mean(r["bound"])),
                         "alpha_min": float(r["alpha_t"].min()), "alpha_max": float(r["alpha_t"].max())})
    # the rolling rule aimed at Olist's own on-time rate, for a like-for-like promise length
    match_rate = float(np.mean(y_te <= olist))
    rm = C.aci_stream(P[te], D[te], b_te, y_te, hist, 1 - match_rate, 0.0, WINDOW)["bound"]
    rolling_match = {"target": match_rate, "coverage": float(np.mean(y_te <= rm)), "mean_bound": float(np.mean(rm)),
                     "median_bound": float(np.median(rm))}
    methods = []
    weekly = {"weeks": sorted(set(week))}
    for k, b in bounds.items():
        cov = y_te <= b
        bym = pd.Series(cov).groupby(month).mean()
        byr = pd.Series(cov).groupby(region).mean()
        methods.append({"key": k, "name": names[k], "coverage": float(cov.mean()), "mean_bound": float(np.mean(b)),
                        "median_bound": float(np.median(b)), "worst_month": [bym.idxmin(), float(bym.min())],
                        "worst_region": [byr.idxmin(), float(byr.min())], "by_region": byr.to_dict(),
                        "by_month": bym.to_dict()})
        weekly[k] = pd.Series(cov).groupby(week).mean().reindex(weekly["weeks"]).tolist()
    wk = pd.Series(np.ones(len(week))).groupby(week).size().reindex(weekly["weeks"])
    weekly["n"] = wk.astype(int).tolist()
    weekly["olist"] = pd.Series(y_te <= olist).groupby(week).mean().reindex(weekly["weeks"]).tolist()
    weekly["alpha_t"] = pd.Series(aci["alpha_t"]).groupby(week).mean().reindex(weekly["weeks"]).tolist()
    weekly["aci_bound"] = pd.Series(aci["bound"]).groupby(week).median().reindex(weekly["weeks"]).tolist()

    olist_cov = y_te <= olist
    reg = pd.DataFrame({"r": region, "y": y_te, "olist": olist_cov})
    regions = reg.groupby("r").agg(n=("y", "size"), olist=("olist", "mean")).reset_index().to_dict("records")
    month_tbl = pd.DataFrame({"m": month, "y": y_te, "o": olist_cov, "p": olist}).groupby("m").agg(
        n=("y", "size"), median_lead=("y", "median"), p90_lead=("y", lambda s: s.quantile(0.9)), on_time=("o", "mean"),
        median_promise=("p", "median")).reset_index().to_dict("records")
    # censoring: orders bought in the test window and still not delivered when the data end
    o_all = pd.read_csv(O.RAW / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp"])
    win = (o_all["order_purchase_timestamp"] >= pd.Timestamp(TEST[0])) & (o_all["order_purchase_timestamp"] < pd.Timestamp(TEST[1]))
    open_share = float(o_all.loc[win, "order_status"].isin(["shipped", "invoiced", "processing", "approved", "created"]).mean())
    import scipy
    import sklearn
    data = {"p030": r4({
        "data": log, "windows": {"train": TRAIN, "calib": CALIB, "test": TEST},
        "n": {"train": int(tr.sum()), "calib": int(ca.sum()), "test": int(te.sum())}, "open_share_test": open_share,
        "alpha": ALPHA, "gamma": GAMMA, "window": WINDOW,
        "olist": {"on_time": float(olist_cov.mean()), "mean_promise": float(np.mean(olist)),
                  "median_promise": float(np.median(olist)), "median_lead": float(np.median(y_te)),
                  "slack_median": float(np.median(olist - y_te))},
        "model": {"mae_median": float(np.mean(np.abs(med_te - y_te))), "q90_coverage_raw": float(np.mean(y_te <= b_te)),
                  "q90_coverage_calib": float(np.mean(y_ca <= b_ca))},
        "frontier": front, "gaps": gaps, "gap_median_model": gap_median,
        "methods": methods, "aci_sensitivity": sens, "rolling_match": rolling_match, "weekly": weekly, "regions": regions, "months": month_tbl}),
        "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                     "scikit-learn": sklearn.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
