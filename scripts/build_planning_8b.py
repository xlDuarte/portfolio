"""Phase 8b: volume of forged parts via state space (#027), hierarchical S&OP with MinT (#062) and bursty API
traffic with MMPP (#065). Writes site/data/planning-8b.json.

    python scripts/fetch_hf.py fetch fred-md     # #027 (not versioned)
    python scripts/build_planning_8b.py [027] [062] [065]

#062 and #065 use versioned data (data/hier-sales, data/azure-llm).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from markets.forecast import boot_diff, scores  # noqa: E402
from markets.risk import crps_normal  # noqa: E402
from planning import arrivals as A  # noqa: E402
from planning import hierarchy as H  # noqa: E402
from planning import statespace as SS  # noqa: E402

OUT = ROOT / "site" / "data" / "planning-8b.json"
r4 = lambda v: float(round(float(v), 4))  # noqa: E731


# ---------------------------------------------------------------- #027
def p027() -> dict:
    from markets.data import fred_md
    y = fred_md("IPDMAT")
    x = fred_md("AMDMNOx").reindex(y.index)
    assert x.notna().all()
    idx = y.index
    origins = list(range(int(np.searchsorted(idx, np.datetime64("2000-01-01"))),
                         int(np.searchsorted(idx, np.datetime64("2024-06-01"))) + 1))
    t0 = time.time()
    o = SS.rolling(y.to_numpy(), x.to_numpy(), origins)
    print(f"  027 rolling: {time.time() - t0:.0f}s", file=sys.stderr)
    H_ = (1, 3, 6, 12)
    res = {m: {str(h): {k: r4(v) if k != "n" else v for k, v in scores(o[m][h]).items()} for h in H_}
           for m in SS.MODELS}
    rw = "passeio aleatório"
    for m in SS.MODELS:
        if m == rw:
            continue
        for h in H_:
            a = crps_normal(o[rw][h]["y"], o[rw][h]["mu"], o[rw][h]["sd"])
            b = crps_normal(o[m][h]["y"], o[m][h]["mu"], o[m][h]["sd"])
            res[m][str(h)]["diff_vs_rw"] = r4(np.mean(b - a))
            res[m][str(h)]["ci"] = [r4(v) for v in boot_diff(a, b, block=12)]
    # Leading-indicator test: VAR with orders against the nested AR(2).
    var_ar = {}
    for h in H_:
        a = crps_normal(o["AR(2) nas variações"][h]["y"], o["AR(2) nas variações"][h]["mu"], o["AR(2) nas variações"][h]["sd"])
        b = crps_normal(o["VAR(2) com encomendas"][h]["y"], o["VAR(2) com encomendas"][h]["mu"], o["VAR(2) com encomendas"][h]["sd"])
        var_ar[str(h)] = {"diff": float(f"{np.mean(b - a):.3g}"), "ci": [float(f"{v:.3g}") for v in boot_diff(a, b, block=12)]}
    # Great recession: origins from 2008-01 to 2009-06, horizon 6.
    tt = o[rw][6]["t"]
    crisis = (idx[tt] >= "2008-01-01") & (idx[tt] <= "2009-06-01")
    crisis_crps = {m: r4(np.mean(crps_normal(o[m][6]["y"][crisis], o[m][6]["mu"][crisis], o[m][6]["sd"][crisis])))
                   for m in SS.MODELS}
    crisis_cov = {m: r4(np.mean(np.abs((o[m][6]["y"][crisis] - o[m][6]["mu"][crisis]) / o[m][6]["sd"][crisis])
                                <= stats.norm.ppf(0.9))) for m in SS.MODELS}
    ly, lx = np.log(y.to_numpy()), np.log(x.to_numpy())
    cc = SS.cross_correlation(np.diff(ly), np.diff(lx), 12)
    # Full-sample local linear trend since 1990: smoothed level and its band.
    s = (idx >= "1990-01-01")
    res_llt = SS._uc(SS.UC_SPECS["tendência local"], ly[s])
    slope = 1200 * res_llt.smoothed_state[1]           # % per year
    slope_sd = 1200 * np.sqrt(res_llt.smoothed_state_cov[1, 1])
    res_ll = SS._uc(SS.UC_SPECS["nível local"], ly[s])
    pn = dict(zip(res_ll.model.param_names, res_ll.params))
    irr_share = pn["sigma2.irregular"] / (pn["sigma2.irregular"] + pn["sigma2.level"])
    # Fan from 12 months before the end with the VAR.
    t_end = len(ly) - 13
    lo = t_end + 1 - 360
    m_, s_ = SS.var_cum_forecast(np.column_stack([np.diff(ly[lo:t_end + 1]), np.diff(lx[lo:t_end + 1])]), 2, 12)
    mu = ly[t_end] + m_
    show = idx >= "2005-01-01"
    z80, z95 = stats.norm.ppf(0.9), stats.norm.ppf(0.975)
    ser = {
        "t": [d.strftime("%Y-%m") for d in idx[show]],
        "y": [r4(v) for v in y[show]],
        "f_t": [d.strftime("%Y-%m") for d in idx[t_end + 1:t_end + 13]],
        "f_mid": [r4(np.exp(v)) for v in mu],
        "f_lo80": [r4(np.exp(v - z80 * w)) for v, w in zip(mu, s_)],
        "f_hi80": [r4(np.exp(v + z80 * w)) for v, w in zip(mu, s_)],
        "f_lo95": [r4(np.exp(v - z95 * w)) for v, w in zip(mu, s_)],
        "f_hi95": [r4(np.exp(v + z95 * w)) for v, w in zip(mu, s_)],
        "origin": idx[t_end].strftime("%Y-%m"),
        "slope": [r4(v) for v in slope[-show.sum():]],
        "slope_lo": [r4(v - 2 * w) for v, w in zip(slope[-show.sum():], slope_sd[-show.sum():])],
        "slope_hi": [r4(v + 2 * w) for v, w in zip(slope[-show.sum():], slope_sd[-show.sum():])],
    }
    return {"series": "IPDMAT", "indicator": "AMDMNOx", "first": idx[0].strftime("%Y-%m"),
            "last": idx[-1].strftime("%Y-%m"), "months": int(len(y)),
            "origins": [idx[origins[0]].strftime("%Y-%m"), idx[origins[-1]].strftime("%Y-%m")],
            "n_origins": int(len(o[rw][12]["y"])), "scores": res, "crisis_h6": crisis_crps,
            "crisis_cov80_h6": crisis_cov, "crisis_n": int(crisis.sum()), "xcorr": {str(k): r4(v) for k, v in cc.items()},
            "irregular_share": float(f"{irr_share:.3g}"),
            "var_vs_ar": var_ar, "chart": ser}


# ---------------------------------------------------------------- #062
def weekly_pasta() -> pd.DataFrame:
    w = pd.read_csv(ROOT / "data" / "hier-sales" / "pasta_daily.csv.gz", index_col=0, parse_dates=True)
    w = w.fillna(0.0)  # all-missing days are store holidays
    wk = w.resample("W-SUN").sum()
    days = w.resample("W-SUN").size()
    return wk[days == 7]


def p062(n_test: int = 104, hmax: int = 8) -> dict:
    wk = weekly_pasta()
    groups = [c.split("_")[0] for c in wk.columns]
    S, levels, brands = H.summing_matrix(groups)
    Yb = wk.to_numpy()
    Yall = Yb @ S.T
    T, n = Yall.shape
    lev = np.array(levels)
    origins = list(range(T - n_test - hmax, T - hmax))
    errs = {m: [] for m in H.METHODS}   # per origin: array (hmax, n) of |error| / scale
    signed = {m: [] for m in H.METHODS}
    lam, incoh = [], []
    path = {m: [] for m in ("base", "bottom-up", "MinT shrink")}
    for t in origins:
        hist = Yall[:t + 1]
        base, alpha, resid = H.ses(hist)
        rec = H.reconcile(S, base, resid, Yb[:t + 1])
        lam.append(rec.pop("_lambda"))
        incoh.append(abs(base[1 + len(brands):].sum() - base[0]) / base[0])
        scale = H.mase_scale(hist)
        actual = Yall[t + 1:t + 1 + hmax]
        for m in H.METHODS:
            e = actual - rec[m][None, :]
            errs[m].append(np.abs(e) / scale[None, :])
            signed[m].append(e[:, 0])
        for m in path:
            path[m].append(float(rec[m][0]))
    E = {m: np.stack(errs[m]) for m in H.METHODS}  # origins × h × n
    levels_u = ["total", "marca", "SKU", "todas"]

    def lvl_mask(L):
        return np.ones(n, bool) if L == "todas" else lev == L

    table = {}
    for m in H.METHODS:
        table[m] = {}
        for L in levels_u:
            mk = lvl_mask(L)
            table[m][L] = {"h1": r4(np.nanmean(E[m][:, 0, mk])), "h1_8": r4(np.nanmean(E[m][:, :, mk]))}
    ci = {}
    for ref in ("base", "bottom-up"):
        ci[ref] = {}
        for L in levels_u:
            mk = lvl_mask(L)
            a = np.nanmean(E[ref][:, :, mk], axis=(1, 2))
            b = np.nanmean(E["MinT shrink"][:, :, mk], axis=(1, 2))
            ci[ref][L] = {"rel": r4(b.mean() / a.mean() - 1), "ci": [r4(v / a.mean()) for v in boot_diff(a, b, block=8)]}
    t_axis = [wk.index[t + 1].strftime("%Y-%m-%d") for t in origins]
    return {"weeks": int(T), "first": wk.index[0].strftime("%Y-%m-%d"), "last": wk.index[-1].strftime("%Y-%m-%d"),
            "skus": int(len(groups)), "brands": {b: int(groups.count(b)) for b in brands}, "series": int(n),
            "n_test": n_test, "hmax": hmax, "mase": table, "mint_rel": ci, "shrink_lambda": r4(np.mean(lam)),
            "incoherence": r4(np.mean(incoh)), "zero_share_sku": r4(float((Yb == 0).mean())),
            "chart": {"t": t_axis, "actual": [r4(v) for v in Yall[[t + 1 for t in origins], 0]],
                      **{m: [r4(v) for v in path[m]] for m in path}}}


# ---------------------------------------------------------------- #065
DAY_TYPES = ["útil", "fim de semana", "fim de semana", "útil", "útil", "útil", "útil"]  # 2024-05-10 is a Friday
TRAIN_DAYS, TEST_DAYS = [0, 1, 2, 3, 4], [5, 6]


def p065(kmax: int = 6, n_sim: int = 20) -> dict:
    per_s = pd.read_csv(ROOT / "data" / "azure-llm" / "code_counts_1s.csv.gz", comment="#")["requests"].to_numpy()
    y = A.bin_counts(per_s).astype(float)
    D = A.BINS_DAY
    wk = A.profile(y, [d for d in TRAIN_DAYS if DAY_TYPES[d] == "útil"])
    we = A.profile(y, [d for d in TRAIN_DAYS if DAY_TYPES[d] != "útil"])
    r = np.concatenate([wk if t == "útil" else we for t in DAY_TYPES])
    tr = slice(0, len(TRAIN_DAYS) * D)
    te = slice(len(TRAIN_DAYS) * D, 7 * D)
    ytr, rtr, yte, rte = y[tr], r[tr], y[te], r[te]
    fits, bic = {}, {}
    for K in range(1, kmax + 1):
        t0 = time.time()
        fits[K] = A.MMPP(K).fit(ytr, rtr)
        bic[K] = fits[K].bic(len(ytr))
        print(f"  065 K={K}: BIC {bic[K]:.0f} ({time.time() - t0:.0f}s, {fits[K].iters} it)", file=sys.stderr)
    kbest = min(bic, key=bic.get)
    mm = fits[kbest]
    lam0 = ytr.mean()
    k_nb = A.fit_nb(ytr, rtr)
    pred = mm.predictive(y, r)[te]
    mu_mm = rte[:, None] * mm.lam[None, :]
    models = {
        "Poisson constante": (A.poisson_logpmf(yte, lam0), np.full(len(yte), stats.poisson.ppf(0.99, lam0))),
        "Poisson com ciclo diário (NHPP)": (A.poisson_logpmf(yte, rte), stats.poisson.ppf(0.99, rte)),
        "Binomial negativa com ciclo": (stats.nbinom.logpmf(yte, k_nb, k_nb / (k_nb + rte)),
                                        stats.nbinom.ppf(0.99, k_nb, k_nb / (k_nb + rte))),
        f"MMPP com {kbest} estados": (np.log((pred * np.exp(A.poisson_logpmf(yte[:, None], mu_mm))).sum(1)),
                                      A.mixture_quantile(pred, mu_mm, 0.99)),
    }
    test = {}
    for name, (lp, q99) in models.items():
        test[name] = {"log_score": r4(np.mean(lp)), "exceed99": r4(np.mean(yte > q99)),
                      "provision": r4(np.mean(q99) / np.mean(yte))}
    # Burstiness across time scales: real test days against simulations of each fitted model.
    win = [1, 6, 30, 90, 360, 1080]
    rng = np.random.default_rng(65)
    idc = {"real": A.idc_resid(yte, rte, win)}
    acf = {"real": A.pearson_acf(yte, rte)}
    sims = {"Poisson com ciclo diário (NHPP)": lambda: rng.poisson(rte),
            "Binomial negativa com ciclo": lambda: rng.negative_binomial(k_nb, k_nb / (k_nb + rte)),
            f"MMPP com {kbest} estados": lambda: mm.simulate(rte, rng)}
    for name, f in sims.items():
        draws = [f().astype(float) for _ in range(n_sim)]
        vals = [A.idc_resid(d, rte, win) for d in draws]
        idc[name] = {w: r4(np.mean([v[w] for v in vals])) for w in vals[0]}
        av = [A.pearson_acf(d, rte) for d in draws]
        acf[name] = {k: r4(np.mean([v[k] for v in av])) for k in av[0]}
    # Paired log-score difference MMPP − NB by moving blocks of one hour.
    mm_name = f"MMPP com {kbest} estados"
    ls_ci = [r4(v) for v in boot_diff(models["Binomial negativa com ciclo"][0], models[mm_name][0], block=360)]
    states = [{"lambda": r4(mm.lam[k]), "share": r4(mm.stationary()[k]),
               "sojourn_s": r4(A.BIN_S / max(1 - mm.P[k, k], 1e-9))} for k in range(kbest)]
    # Chart: 3 hours of the first test day at 10 s resolution, from 14:00 to 17:00 UTC.
    a0 = len(TRAIN_DAYS) * D + 14 * 360
    sl = slice(a0, a0 + 3 * 360)
    q_nh = stats.poisson.ppf(0.99, r[sl])
    q_mm = models[f"MMPP com {kbest} estados"][1][a0 - te.start:a0 - te.start + 3 * 360]
    hourly = y.reshape(7 * 24, 360).sum(1)
    return {"start_utc": "2024-05-10T00:00:00Z", "days": 7, "requests": int(per_s.sum()),
            "mean_per_s": r4(per_s.mean()), "peak_per_s": int(per_s.max()), "bin_s": A.BIN_S,
            "idc_raw_1min": r4(A.idc(per_s.astype(float), [60])[60]),
            "level_test_vs_profile": r4(yte.sum() / rte.sum()),
            "train_days": TRAIN_DAYS, "test_days": TEST_DAYS, "day_types": DAY_TYPES,
            "bic": {str(k): r4(v) for k, v in bic.items()}, "k_best": int(kbest), "states": states,
            "nb_k": r4(k_nb), "test": test, "logscore_diff_ci": ls_ci,
            "acf": {k: {str(l): r4(v) for l, v in d.items()} for k, d in acf.items()}, "idc": {k: {str(w): r4(v) for w, v in d.items()} for k, d in idc.items()},
            "chart": {"t0": "2024-05-15 14:00", "y": [int(v) for v in y[sl]], "r": [r4(v) for v in r[sl]],
                      "q_nhpp": [int(v) for v in q_nh], "q_mmpp": [int(v) for v in q_mm]},
            "hourly": [int(v) for v in hourly]}


PARTS = {"027": p027, "062": p062, "065": p065}


def main(parts) -> None:
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for p in parts:
        t0 = time.time()
        data[f"p{p}"] = PARTS[p]()
        print(f"{p}: {time.time() - t0:.0f}s", file=sys.stderr)
    import scipy
    import statsmodels
    data["versions"] = {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "statsmodels": statsmodels.__version__}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:] or list(PARTS))
