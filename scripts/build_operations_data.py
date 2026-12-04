"""Phase 7a results → site/data/operations.json  (#002, #094, #019, #013, #067).

    python scripts/fetch_hf.py fetch olist        # once: Olist CSVs into data/external/hf/olist/ (not versioned)
    python scripts/build_operations_data.py       # ≈ 2–3 min, deterministic (fixed seeds)

Car-part demand is real (expsmooth, versioned). Olist orders are real (CC BY-NC-SA 4.0); only aggregates are written.
Hypotheses (costs, handling time, hub shifts) are named in the JSON next to the numbers they produce.
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operations import intermittent as I  # noqa: E402
from operations import inventory as V  # noqa: E402
from operations import leadtime as LT  # noqa: E402
from operations import queues as Q  # noqa: E402
from operations.data import carparts_panel, load_orders, OLIST  # noqa: E402

OUT = ROOT / "site" / "data" / "operations.json"
def r3(v, d=4):
    """rounded float; None for NaN (JSON has no NaN)"""
    v = float(v)
    return None if np.isnan(v) else float(round(v, d))


# ------------------------------------------------------------------------------------------------ #002
def part_002(tr, te, ids):
    adi, cv2, lab = I.sbc_class(tr)
    classes = {k: int((lab == k).sum()) for k in ("smooth", "erratic", "intermittent", "lumpy")}
    rng = np.random.default_rng(2)
    pick = np.sort(rng.choice(len(tr), 700, replace=False))
    fc = I.forecasts(tr)
    acc = {k: {m: r3(v) for m, v in I.accuracy(te, tr, fc[k]["next"]).items()} for k in fc}
    f, rm = fc["SBA"]["next"], fc["SBA"]["rmse"]
    grid = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995]
    curves = {}
    for name, fn in (("normal", lambda p: I.level_normal(f, rm, p)), ("nbinom", lambda p: I.level_nbinom(f, rm, p)),
                     ("empirical", lambda p: I.level_empirical(tr, p))):
        rows = [I.evaluate_levels(fn(p), te, tr) for p in grid]
        curves[name] = {k: [r3(r[k]) for r in rows] for k in ("csl", "fill", "on_hand", "S_mean")}
    # one lumpy part to show how the methods follow a series
    lumpy = np.flatnonzero(lab == "lumpy")
    ex = int(lumpy[np.argmax(tr[lumpy].sum(1))])
    y = np.concatenate([tr[ex], te[ex]])
    full = I.forecasts(y[None, :])
    example = {"part": ids[ex], "y": y.astype(int).tolist(), "train": tr.shape[1],
               "fit": {k: [None if np.isnan(v) else r3(v, 3) for v in full[k]["fit"][0]] for k in ("SES", "SBA", "TSB")}}
    return {"n": len(tr), "months": [tr.shape[1], te.shape[1]], "classes": classes,
            "scatter": {"adi": [r3(v, 3) for v in adi[pick]], "cv2": [r3(v, 3) for v in cv2[pick]]},
            "cut": {"adi": I.ADI_CUT, "cv2": I.CV2_CUT},
            "share_zero_test": r3((te == 0).mean()), "mean_demand_median": r3(np.median(tr.mean(1)), 3),
            "accuracy": acc, "alpha": 0.1, "beta": 0.1, "lead_time": 1, "targets": grid, "levels": curves,
            "example": example}


# ------------------------------------------------------------------------------------------------ #094
def policies(tr, L, h, b, K):
    pol = {k: {"s": [], "S": [], "pred": []} for k in ("sS_nb", "sS_emp", "base", "textbook")}
    for y in tr:
        m, v = y.mean(), y.var(ddof=1)
        p = V.nbinom_pmf(m, v)
        s, S, c = V.optimal_sS(p, L, h, b, K)
        pol["sS_nb"]["s"].append(s); pol["sS_nb"]["S"].append(S); pol["sS_nb"]["pred"].append(c)
        pe = np.bincount(y.astype(int)) / len(y)
        s2, S2, c2 = V.optimal_sS(pe, L, h, b, K)
        pol["sS_emp"]["s"].append(s2); pol["sS_emp"]["S"].append(S2); pol["sS_emp"]["pred"].append(c2)
        q = V.convolve_power(p, L + 1)
        Sb = int(np.searchsorted(np.cumsum(q), b / (b + h)))
        pol["base"]["s"].append(Sb - 1); pol["base"]["S"].append(Sb); pol["base"]["pred"].append(V.sS_cost(p, L, h, b, K, Sb - 1, Sb))
        Qe = max(1, int(round(np.sqrt(2 * K * m / h))))
        rop = int(np.ceil((L + 1) * m + stats.norm.ppf(b / (b + h)) * np.sqrt((L + 1) * v)))
        pol["textbook"]["s"].append(rop); pol["textbook"]["S"].append(rop + Qe)
        pol["textbook"]["pred"].append(V.sS_cost(p, L, h, b, K, rop, rop + Qe))
    return pol


def part_094(tr, te):
    L, h, b = 1, 1.0, 9.0
    # verification on one demand law: renewal formula, value iteration and simulation
    p = V.nbinom_pmf(1.5, 4.0)
    s, S, c = V.optimal_sS(p, L, h, b, 10.0)
    g, target, xs = V.value_iteration(p, L, h, b, 10.0, -15, 40)
    order_x = xs[target != xs]
    rng = np.random.default_rng(94)
    D = rng.choice(len(p), size=(200, 5000), p=p)
    sim = V.simulate(D, np.full(200, s), np.full(200, S), L, h, b, 10.0)["cost"] / 5000
    surface = {"s": list(range(-2, 9)), "S": list(range(4, 19))}
    surface["cost"] = [[r3(V.sS_cost(p, L, h, b, 10.0, si, Si), 3) if Si > si else None for Si in surface["S"]] for si in surface["s"]]
    verify = {"demand": {"mean": 1.5, "var": 4.0}, "renewal": {"s": s, "S": S, "cost": r3(c)},
              "value_iteration": {"gain": r3(g), "s": int(order_x.max()), "S": sorted({int(v) for v in target[target != xs]})},
              "simulation": {"mean": r3(sim.mean()), "ci95": r3(1.96 * sim.std(ddof=1) / np.sqrt(len(sim))), "periods": 200 * 5000},
              "surface": surface}
    out = {"L": L, "h": h, "b": b, "verify": verify, "by_K": {}}
    names = {"sS_nb": "(s, S) ótima, demanda binomial negativa", "sS_emp": "(s, S) ótima, demanda empírica do treino",
             "base": "Estoque-base (ignora K)", "textbook": "Livro: ponto de pedido normal + lote econômico"}
    for K in (2.0, 10.0, 50.0):
        pol = policies(tr, L, h, b, K)
        rows = {}
        real = {}
        for k, pz in pol.items():
            r = V.simulate(te, np.array(pz["s"]), np.array(pz["S"]), L, h, b, K)
            real[k] = r["cost"]
            rows[k] = {"name": names[k], "pred": r3(np.mean(pz["pred"]), 3), "real": r3(r["cost"].sum() / te.size, 3),
                       "fill": r3(r["served"].sum() / te.sum()), "orders": r3(r["orders"].mean(), 2),
                       "hold": r3(r["hold"].sum() / te.size, 3), "back": r3(r["back"].sum() / te.size, 3)}
        # paired bootstrap over parts: realised saving of the NB (s, S) against each alternative
        rng = np.random.default_rng(int(K))
        idx = rng.integers(0, len(tr), (2000, len(tr)))
        for k in ("base", "textbook", "sS_emp"):
            ratio = real["sS_nb"][idx].sum(1) / real[k][idx].sum(1)
            rows[k]["saving_vs_nb"] = [r3(1 - np.quantile(ratio, 0.975)), r3(1 - real["sS_nb"].sum() / real[k].sum()), r3(1 - np.quantile(ratio, 0.025))]
        out["by_K"][str(int(K))] = rows
    return out


# ------------------------------------------------------------------------------------------------ #019
def part_019(o, quality):
    items = pd.read_csv(OLIST / "olist_order_items_dataset.csv", usecols=["order_id", "product_id"])
    prods = pd.read_csv(OLIST / "olist_products_dataset.csv", usecols=["product_id", "product_category_name"])
    auto_ids = set(items.merge(prods, on="product_id").query("product_category_name == 'automotivo'").order_id)
    o = o.assign(auto=o.order_id.isin(auto_ids), region=o.customer_state.map(LT.REGION))
    d = o[o.order_status == "delivered"].dropna(subset=["total"])
    y17 = d.order_purchase_timestamp < "2018-01-01"
    segs = {"Todos os pedidos": d, "Peças automotivas": d[d.auto]}
    for r in ("Sudeste", "Sul", "Centro-Oeste", "Nordeste", "Norte"):
        segs[r] = d[d.region == r]
    seg_out = {}
    for name, x in segs.items():
        ft = LT.fit(x.total.values)
        qs = {str(q): [r3(v, 2) for v in LT.quantile_ci(x.total.values, q)] for q in (0.5, 0.9, 0.95)}
        tr17, te18 = x[x.order_purchase_timestamp < "2018-01-01"].total.values, x[x.order_purchase_timestamp >= "2018-01-01"].total.values
        f17 = LT.fit(tr17)
        sla = {"empírico": float(np.quantile(tr17, 0.95)), **{k: v["q"]["0.95"] for k, v in f17["models"].items()}}
        seg_out[name] = {"n": ft["n"], "best": ft["best"],
                         "models": {k: {"d_aic": r3(v["d_aic"], 1), "q95": r3(v["q"]["0.95"], 2), "q90": r3(v["q"]["0.9"], 2)} for k, v in ft["models"].items()},
                         "empirical": qs, "on_time": r3((x.total <= x.promise).mean()),
                         "oot": {"n_2017": int(len(tr17)), "n_2018": int(len(te18)),
                                 "sla": {k: r3(v, 2) for k, v in sla.items()},
                                 "coverage_2018": {k: r3(LT.coverage(v, te18)) for k, v in sla.items()}}}
    # censoring: shipped but never delivered by the end of the data
    snap = pd.read_csv(OLIST / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp"]).order_purchase_timestamp.max()
    sh = o[(o.order_status == "shipped") & o.order_delivered_carrier_date.notna()]
    t = np.concatenate([d.total.values, ((snap - sh.order_purchase_timestamp) / pd.Timedelta(days=1)).values])
    e = np.concatenate([np.ones(len(d)), np.zeros(len(sh))])
    km = {"censored": int(len(sh)), "snapshot": str(snap.date()),
          "q95_km": r3(LT.km_quantile(t, e, 0.95), 2), "q95_delivered": r3(np.quantile(d.total, 0.95), 2),
          "q99_km": r3(LT.km_quantile(t, e, 0.99), 2), "q99_delivered": r3(np.quantile(d.total, 0.99), 2)}
    stages = {}
    for name, x in (("Todos os pedidos", d), ("Peças automotivas", d[d.auto])):
        s = x[["approval", "handling", "transit"]]
        stages[name] = {k: {"median": r3(s[k].median(), 2), "mean": r3(s[k].mean(), 2), "p90": r3(s[k].quantile(0.9), 2)} for k in s}
        stages[name]["corr_handling_transit"] = r3(s.handling.corr(s.transit, method="spearman"), 3)
    grid = np.round(np.arange(0, 60.5, 0.5), 2)
    a = d[d.auto].total.values
    fa = LT.fit(a)["models"]
    curves = {"grid": grid.tolist(), "ecdf_auto": [r3(v) for v in LT.ecdf_points(a, grid)],
              "ecdf_all": [r3(v) for v in LT.ecdf_points(d.total.values, grid)],
              **{f"cdf_{k}": [r3(v) for v in LT.DISTS[k].cdf(grid, *fa[k]["params"])] for k in ("lognormal", "gamma")}}
    return {"quality": quality, "segments": seg_out, "censoring": km, "stages": stages, "curves": curves,
            "auto_orders": int(d.auto.sum())}


# ------------------------------------------------------------------------------------------------ #013
def hourly(o, start, end):
    ts = o.order_purchase_timestamp
    idx = pd.date_range(start, end, freq="h", inclusive="left")
    return ts.dt.floor("h").value_counts().reindex(idx, fill_value=0)


def part_013(o):
    mu = 5.0                                               # hypothesis: 12 min of handling per order → 5 per hour
    h = hourly(o, "2017-03-06", "2018-08-27")              # whole weeks starting on a Monday
    how = h.index.dayofweek * 24 + h.index.hour
    wk = (h.index - h.index[0]).days // 7
    M = pd.DataFrame({"y": h.values, "how": how, "wk": wk})
    prof = M.groupby("how").y.mean()
    lvl = M.groupby("wk").y.sum()
    M["e"] = prof.reindex(M.how).values * M.wk.map(lvl / lvl.mean()).values
    disp_raw = float(M.groupby("how").y.agg(lambda v: v.var(ddof=1) / v.mean()).median())
    pearson = float(((M.y - M.e) ** 2 / M.e).sum() / (len(M) - 168 - len(lvl)))
    # verification of the simulator against Erlang C and Little's law
    rng = np.random.default_rng(13)
    ver = []
    for c, lam in ((1, 4.0), (3, 12.0), (6, 27.0)):
        reps = []
        for _ in range(20):
            a = np.cumsum(rng.exponential(1 / lam, 40000)); s = rng.exponential(1 / mu, 40000)
            out = Q.simulate(a, s, c); w = out["wait"][2000:]
            L = Q.time_average_in_system(a, out["sojourn"], a[2000], a[-1])
            lam_hat = (len(a) - 2000) / (a[-1] - a[2000])
            reps.append((w.mean() * 60, (w > 0).mean(), L, lam_hat * out["sojourn"][2000:].mean()))
        reps = np.array(reps); m = reps.mean(0); se = reps.std(0, ddof=1) / np.sqrt(len(reps))
        th = Q.mmc(lam, mu, c)
        ver.append({"c": c, "lam": lam, "rho": r3(th["rho"], 3), "wq_sim": r3(m[0], 2), "wq_ci": r3(1.96 * se[0], 2),
                    "wq_th": r3(th["wq"] * 60, 2), "pw_sim": r3(m[1], 3), "pw_th": r3(th["pw"], 3),
                    "L": r3(m[2], 3), "lamW": r3(m[3], 3)})
    # staffing by hour of the week, planned on the 8 weeks before, replayed on the next 8 weeks of real arrivals
    tau, alpha = 0.25, 0.20                                 # target: P(wait > 15 min) ≤ 20 %
    plan_h = hourly(o, "2018-01-08", "2018-03-05")
    lam_how = plan_h.groupby(plan_h.index.dayofweek * 24 + plan_h.index.hour).mean()
    sipp = np.array([Q.staff_for(l, mu, tau, alpha) for l in lam_how.values])
    const = np.full(168, sipp.max())
    t0 = pd.Timestamp("2018-03-05")
    rep_o = o[(o.order_purchase_timestamp >= t0) & (o.order_purchase_timestamp < t0 + pd.Timedelta(weeks=8))]
    arr = np.sort(((rep_o.order_purchase_timestamp - t0) / pd.Timedelta(hours=1)).values)
    srv = Q.lognormal_service(np.random.default_rng(130), len(arr), 1 / mu, 0.5)
    staffing = {}
    for name, plan in (("Constante no pico", const), ("Hora a hora (SIPP)", sipp)):
        out = Q.simulate(arr, srv, lambda hh, plan=plan: plan[int(hh) % 168])
        w = out["wait"] * 60
        how_a = (np.floor(arr).astype(int)) % 168
        by = pd.Series(w <= 15).groupby(how_a).mean()
        staffing[name] = {"staff_hours_per_week": int(plan.sum()), "within15": r3((w <= 15).mean()),
                          "mean_wait": r3(w.mean(), 2), "p95_wait": r3(np.quantile(w, 0.95), 2),
                          "worst_hour_within15": r3(by.min()), "hours_below_target": int((by < 1 - alpha).sum())}
    return {"mu_per_hour": mu, "service_scv": 0.5, "target": {"minutes": 15, "alpha": alpha},
            "profile": [r3(v, 3) for v in prof.values], "dispersion_raw_median": r3(disp_raw, 3),
            "dispersion_after_level": r3(pearson, 3), "weeks": int(len(lvl)), "verify": ver,
            "plan": {"weeks": "8/1 a 4/3/2018", "lam": [r3(v, 3) for v in lam_how.values], "sipp": sipp.tolist()},
            "replay": {"weeks": "5/3 a 29/4/2018", "orders": int(len(arr))}, "staffing": staffing}


# ------------------------------------------------------------------------------------------------ #067
def daily_model(y: pd.Series, origin: pd.Timestamp, H: int = 14, window: int = 28):
    """Log-level forecast: weekday effects from the year before the origin, level = mean de-weekdayed log of the last
    `window` days. Returns the point path (log) for h = 1…H."""
    hist = np.log(y[:origin - pd.Timedelta(days=1)].iloc[-364:])
    wd = hist.groupby(hist.index.dayofweek).mean() - hist.mean()
    base = (hist - wd.reindex(hist.index.dayofweek).values).iloc[-window:].mean()
    days = pd.date_range(origin, periods=H, freq="D")
    return days, base + wd.reindex(days.dayofweek).values


def part_067(o):
    rng = np.random.default_rng(67)
    mu = 5.0
    # Allen–Cunneen against the simulator
    grid = []
    for c in (1, 2, 4, 8):
        for rho in (0.7, 0.9):
            for ca2, cs2 in ((0.5, 0.5), (1.0, 1.0), (2.0, 1.0), (1.0, 2.0)):
                lam = rho * c * mu
                n = 1_000_000
                a = np.cumsum(Q.gamma_interarrivals(rng, n, 1 / lam, ca2)); s = Q.lognormal_service(rng, n, 1 / mu, cs2)
                w = Q.simulate(a, s, c)["wait"]
                blocks = w[n // 10:].reshape(10, -1).mean(1) * 60
                ac = Q.allen_cunneen(lam, mu, c, ca2, cs2) * 60
                grid.append({"c": c, "rho": rho, "ca2": ca2, "cs2": cs2, "sim": r3(blocks.mean(), 2),
                             "ci": r3(1.96 * blocks.std(ddof=1) / np.sqrt(10), 2), "ac": r3(ac, 2),
                             "err": r3(ac / blocks.mean() - 1, 3)})
    # daily orders: forecasts 1–14 days ahead from weekly origins in the test period
    y = o.order_purchase_timestamp.dt.floor("D").value_counts().sort_index()["2017-02-01":"2018-08-28"].asfreq("D", fill_value=0)
    origins_tr = pd.date_range("2017-06-05", "2018-03-26", freq="7D")     # residual quantiles by horizon (training)
    origins_te = pd.date_range("2018-04-02", "2018-08-13", freq="7D")
    H = 14

    def forecast(kind, t):
        """log forecast for h = 1…H from origin t: the model, or the same weekday of the week before the origin"""
        if kind == "model":
            return daily_model(y, t, H)
        last = y[t - pd.Timedelta(days=7):t - pd.Timedelta(days=1)].values
        return pd.date_range(t, periods=H, freq="D"), np.log(np.maximum(last[np.arange(H) % 7], 1))

    def errors(origins, kind):
        E = []
        for t in origins:
            days, f = forecast(kind, t)
            E.append(np.log(np.maximum(y.reindex(days).values, 1)) - f)
        return np.array(E)                                 # origins × horizon

    out = {}
    for kind in ("model", "naive"):
        Etr = errors(origins_tr, kind)
        qlev = [0.025, 0.1, 0.5, 0.9, 0.975]
        qh = np.quantile(Etr, qlev, axis=0)                 # per horizon
        cov80 = cov95 = 0; ape = []; crps = []; n = 0
        paths = []
        for t in origins_te:
            days, f = forecast(kind, t)
            act = y.reindex(days).values.astype(float)
            lo80, hi80 = np.exp(f + qh[1]), np.exp(f + qh[3]); lo95, hi95 = np.exp(f + qh[0]), np.exp(f + qh[4])
            med = np.exp(f + qh[2])
            cov80 += ((act >= lo80) & (act <= hi80)).sum(); cov95 += ((act >= lo95) & (act <= hi95)).sum(); n += H
            ape += list(np.abs(med - act) / act)
            # CRPS from the empirical predictive (training errors by horizon)
            for j in range(H):
                xs = np.exp(f[j] + Etr[:, j])
                crps.append(np.mean(np.abs(xs - act[j])) - 0.5 * np.mean(np.abs(xs[:, None] - xs[None, :])))
            paths.append({"days": [str(d.date()) for d in days], "act": act.astype(int).tolist(), "med": [r3(v, 1) for v in med],
                          "lo80": [r3(v, 1) for v in lo80], "hi80": [r3(v, 1) for v in hi80]})
        out[kind] = {"mape": r3(np.mean(ape)), "cov80": r3(cov80 / n), "cov95": r3(cov95 / n), "crps": r3(np.mean(crps), 2),
                     "origins": len(origins_te), "paths": paths if kind == "model" else None}
    # capacity planning on the forecast: servers per day so that P(utilisation ≤ 0.85) ≥ 90 %
    hours, target = 16.0, 0.85                             # hypothesis: the hub works two 8-hour shifts
    Etr = errors(origins_tr, "model"); q90 = np.quantile(Etr, 0.9, axis=0); q50 = np.quantile(Etr, 0.5, axis=0)
    plan = {"q90": [], "median": []}
    for t in origins_te:
        days, f = daily_model(y, t, H)
        act = y.reindex(days).values.astype(float)
        for key, qq in (("q90", q90), ("median", q50)):
            c = np.ceil(np.exp(f + qq) / mu / (hours * target))
            rho = act / mu / (hours * c)
            plan[key].append({"c": c.tolist(), "rho": rho.tolist()})
    cap = {}
    for key, rows in plan.items():
        rho = np.concatenate([r["rho"] for r in rows]); c = np.concatenate([r["c"] for r in rows])
        cap[key] = {"days": int(len(rho)), "share_ok": r3((rho <= target).mean()), "server_days": int(c.sum()),
                    "rho_p95": r3(np.quantile(rho, 0.95), 3)}
    return {"mu_per_hour": mu, "ac_grid": grid, "forecast": out, "train_origins": len(origins_tr),
            "test": [str(origins_te[0].date()), str((origins_te[-1] + pd.Timedelta(days=H - 1)).date())],
            "capacity": {"hours": hours, "target": target, **cap},
            "daily": {"days": [str(d.date()) for d in y.index], "y": y.astype(int).tolist()}}


def main():
    tr, te, ids = carparts_panel()
    o, quality = load_orders()
    res = {"versions": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__, "pandas": pd.__version__},
           "sources": {"carparts": "Hyndman et al. (2008), pacote R expsmooth, GPL-3 — data/carparts/manifest.json",
                       "olist": "Olist, Brazilian E-Commerce Public Dataset, Kaggle, CC BY-NC-SA 4.0 — data/hf/olist.json"}}
    res["p002"] = part_002(tr, te, ids); print("002 ok", flush=True)
    res["p094"] = part_094(tr, te); print("094 ok", flush=True)
    res["p019"] = part_019(o, quality); print("019 ok", flush=True)
    res["p013"] = part_013(o); print("013 ok", flush=True)
    res["p067"] = part_067(o); print("067 ok", flush=True)
    OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
