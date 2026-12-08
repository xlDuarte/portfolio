"""Phase 9a: customer-base analytics on real wholesale transactions (Online Retail II, UCI, CC BY 4.0).
#039 repeat purchases with BG/NBD, #081 lifetime value with gamma-gamma, #084 RFM segmentation with validation.
Writes site/data/customers-9a.json.

    python scripts/fetch_online_retail.py --verify
    python scripts/build_customers_9a.py [039] [081] [084]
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

from customers import clv as C  # noqa: E402
from customers import segments as SG  # noqa: E402

OUT = ROOT / "site" / "data" / "customers-9a.json"
CAL_END = pd.Timestamp("2010-12-31")
HOLD_END = pd.Timestamp("2011-12-09")
COHORT_END = pd.Timestamp("2010-09-30")       # at least 13 weeks of calibration history
NEW_FROM = pd.Timestamp("2010-03-01")         # sensitivity: customers first seen after a 3-month burn-in
N_BOOT = 100
r4 = lambda v: float(round(float(v), 4))  # noqa: E731
MODELS = {"BG/NBD": ("bg", C.bgnbd_conditional, C.p_alive, C.bgnbd_expected),
          "MBG/NBD": ("mbg", C.mbgnbd_conditional, C.mbg_p_alive, C.mbgnbd_expected)}


def transactions() -> pd.DataFrame:
    inv = pd.read_csv(ROOT / "data" / "online-retail" / "invoices.csv.gz", parse_dates=["timestamp"])
    inv["date"] = inv["timestamp"].dt.normalize()
    return inv.groupby(["customer", "date"], as_index=False)["revenue"].sum()


_cache = {}


def base():
    if "s" not in _cache:
        tx = transactions()
        s = C.rfm_summary(tx, CAL_END, HOLD_END, cohort_end=COHORT_END)
        first = tx.groupby("customer")["date"].min()
        s["first"] = first.loc[s.index]
        th = (HOLD_END - CAL_END).days / 7
        P = {}
        for name, (code, cond, alive, _) in MODELS.items():
            P[name] = C.fit(code, s["x"], s["t_x"], s["age"])
            s[f"e_{code}"] = cond(P[name], s["x"], s["t_x"], s["age"], th)
            s[f"alive_{code}"] = alive(P[name], s["x"], s["t_x"], s["age"])
        s["e_hold"] = s["e_mbg"]              # CLV uses MBG/NBD (no P(alive | x = 0) = 1 artefact)
        s["naive"] = np.where(s["age"] > 0, s["x"] / s["age"] * th, 0.0)
        rep = s[s["x"] > 0]
        g = C.fit_gg(rep["x"], rep["m"])
        s["e_spend"] = C.gg_expected(g, s["x"], s["m"])
        s["clv_hold"] = s["e_hold"] * s["e_spend"]
        s["cal_rev"] = s["m_all"] * (s["x"] + 1)
        _cache.update(tx=tx, s=s, P=P, g=g, th=th)
    return _cache


def holdout_metrics(s: pd.DataFrame) -> dict:
    out = {"customers": int(len(s)), "actual": int(s["x_hold"].sum())}
    for name, col in (("BG/NBD", "e_bg"), ("MBG/NBD", "e_mbg"), ("taxa histórica", "naive")):
        e = s[col]
        out[name] = {"total": r4(e.sum()), "bias": r4(e.sum() / s["x_hold"].sum() - 1),
                     "mae": r4(np.abs(e - s["x_hold"]).mean()), "rmse": r4(np.sqrt(((e - s["x_hold"]) ** 2).mean())),
                     "spearman": r4(stats.spearmanr(e, s["x_hold"]).statistic)}
    return out


# ---------------------------------------------------------------- #039
def p039() -> dict:
    B = base()
    s, P, th, tx = B["s"], B["P"], B["th"], B["tx"]
    rng = np.random.default_rng(39)
    arr = s[["x", "t_x", "age"]].to_numpy()
    names = ["r", "alpha", "a", "b"]
    params, ll = {}, {}
    t0 = time.time()
    for name, (code, *_rest) in MODELS.items():
        boots = []
        for _ in range(N_BOOT):
            i = rng.integers(0, len(arr), len(arr))
            boots.append(C.fit(code, arr[i, 0], arr[i, 1], arr[i, 2], start=tuple(P[name])))
        boots = np.array(boots)
        params[name] = {n: {"est": r4(v), "ci": [r4(np.percentile(boots[:, k], 2.5)), r4(np.percentile(boots[:, k], 97.5))]}
                        for k, (n, v) in enumerate(zip(names, P[name]))}
        params[name]["dropout_mean"] = r4(P[name][2] / (P[name][2] + P[name][3]))
        f = C.bgnbd_ll if code == "bg" else C.mbgnbd_ll
        ll[name] = r4(f(P[name], arr[:, 0], arr[:, 1], arr[:, 2]).sum())
    print(f"  039 bootstrap: {time.time() - t0:.0f}s", file=sys.stderr)
    p = P["BG/NBD"]
    # Frequency fit in calibration (BG/NBD): expected counts sum each customer's own pmf at their age.
    nmax = 7
    exp_counts = np.zeros(nmax + 1)
    for age, n in s["age"].round(1).value_counts().items():
        exp_counts[:nmax] += n * C.bgnbd_count_pmf(p, max(age, 1e-6), nmax - 1)
    exp_counts[nmax] = len(s) - exp_counts[:nmax].sum()
    obs = np.bincount(np.minimum(s["x"], nmax), minlength=nmax + 1)
    chi2 = float(((obs - exp_counts) ** 2 / exp_counts).sum())
    dfree = nmax + 1 - 1 - 4
    freq = {"labels": [str(k) for k in range(nmax)] + [f"{nmax}+"], "observed": obs.tolist(),
            "expected": [r4(v) for v in exp_counts], "chi2": r4(chi2), "df": dfree,
            "p": float(f"{stats.chi2.sf(chi2, dfree):.3g}")}
    # Conditional expectations by calibration frequency.
    bucket = np.minimum(s["x"], 7)
    cond = s.groupby(bucket).agg(n=("x", "size"), actual=("x_hold", "mean"), bg=("e_bg", "mean"),
                                 mbg=("e_mbg", "mean"), naive=("naive", "mean"))
    cond_tab = {(str(int(k)) if k < 7 else "7+"): {c: r4(v) for c, v in row.items()} for k, row in cond.iterrows()}
    # Weekly tracking of cumulative repeat purchases of the cohort.
    weeks = pd.date_range(s["first"].min(), HOLD_END, freq="7D")
    first = s["first"].to_numpy()
    rep = tx[tx["customer"].isin(set(s.index))].merge(s[["first"]], left_on="customer", right_index=True)
    rep_dates = np.sort(rep.loc[rep["date"] > rep["first"], "date"].to_numpy())
    track = {"t": [w.strftime("%Y-%m-%d") for w in weeks], "cal_end": CAL_END.strftime("%Y-%m-%d"),
             "actual": [int(np.searchsorted(rep_dates, np.datetime64(w), side="right")) for w in weeks]}
    for name, (code, _c, _a, expected) in MODELS.items():
        track[code] = [r4(expected(P[name], np.clip((np.datetime64(w) - first) / np.timedelta64(1, "D") / 7, 0, None)).sum())
                       for w in weeks]
    # P(alive) as a ranking of next-year activity, against plain recency.
    active = (s["x_hold"] > 0).astype(int)
    auc = lambda score: r4(stats.mannwhitneyu(score[active == 1], score[active == 0]).statistic  # noqa: E731
                           / (active.sum() * (1 - active).sum()))
    alive = {"auc_bg": auc(s["alive_bg"]), "auc_mbg": auc(s["alive_mbg"]), "auc_recency": auc(-(s["age"] - s["t_x"])),
             "auc_expected": auc(s["e_mbg"]), "active_share": r4(active.mean()),
             "alive_x0_bg": r4(s.loc[s["x"] == 0, "alive_bg"].mean()), "alive_x0_mbg": r4(s.loc[s["x"] == 0, "alive_mbg"].mean()),
             "active_x0": r4(active[s["x"] == 0].mean())}
    # Seasonality: the same models with 23-week holdouts starting in different seasons.
    seasonal = []
    for cal, coh in (("2010-06-30", "2010-03-31"), ("2010-12-31", "2010-09-30"), ("2011-06-30", "2011-03-31")):
        cal, coh = pd.Timestamp(cal), pd.Timestamp(coh)
        ss = C.rfm_summary(tx, cal, cal + pd.Timedelta(weeks=23), cohort_end=coh)
        pp = C.fit("mbg", ss["x"], ss["t_x"], ss["age"])
        e = C.mbgnbd_conditional(pp, ss["x"], ss["t_x"], ss["age"], 23.0)
        seasonal.append({"cal_end": cal.strftime("%Y-%m-%d"),
                         "hold_end": (cal + pd.Timedelta(weeks=23)).strftime("%Y-%m-%d"),
                         "customers": int(len(ss)), "actual": int(ss["x_hold"].sum()), "pred": r4(e.sum()),
                         "bias": r4(e.sum() / ss["x_hold"].sum() - 1)})
    # Sensitivity: customers first seen after a burn-in (more likely to be truly new).
    new = s[s["first"] >= NEW_FROM].copy()
    for name, (code, cond_f, *_r) in MODELS.items():
        pn = C.fit(code, new["x"], new["t_x"], new["age"])
        new[f"e_{code}"] = cond_f(pn, new["x"], new["t_x"], new["age"], th)
    return {"customers": int(len(s)), "cal_end": CAL_END.strftime("%Y-%m-%d"), "hold_end": HOLD_END.strftime("%Y-%m-%d"),
            "cohort_end": COHORT_END.strftime("%Y-%m-%d"), "hold_weeks": r4(th), "zero_repeat": r4((s["x"] == 0).mean()),
            "params": params, "loglik": ll, "freq_fit": freq, "holdout": holdout_metrics(s), "by_frequency": cond_tab,
            "tracking": track, "alive": alive, "seasonal": seasonal,
            "new_cohort": {"from": NEW_FROM.strftime("%Y-%m-%d"), **holdout_metrics(new)},
            "transactions_cal": int((s["x"] + 1).sum())}


# ---------------------------------------------------------------- #081
def p081() -> dict:
    B = base()
    s, g = B["s"], B["g"]
    rep = s[s["x"] > 0]
    rng = np.random.default_rng(81)
    n = len(rep)
    rho = stats.spearmanr(rep["x"], rep["m"]).statistic
    rho_b = []
    for _ in range(1000):
        i = rng.integers(0, n, n)
        rho_b.append(stats.spearmanr(rep["x"].to_numpy()[i], rep["m"].to_numpy()[i]).statistic)
    pop_mean = g[0] * g[2] / (g[1] - 1)
    # Spend prediction for customers who also bought in the holdout.
    both = s[(s["x"] > 0) & (s["x_hold"] > 0)]
    m_hold = both["rev_hold"] / both["x_hold"]
    spend = {"customers": int(len(both)),
             "mae_gg": r4(np.abs(both["e_spend"] - m_hold).mean()),
             "mae_observed": r4(np.abs(both["m"] - m_hold).mean()),
             "mae_population": r4(np.abs(pop_mean - m_hold).mean())}
    # Holdout revenue ranking.
    v = s["rev_hold"].to_numpy()
    sc = {"BG/NBD × gama-gama": s["clv_hold"].to_numpy(), "receita na calibração": s["cal_rev"].to_numpy(),
          "taxa histórica × gasto médio": (s["naive"] * s["m_all"]).to_numpy()}
    oracle_g = C.gini(v, v)
    rank = {k: {"top20": r4(C.lorenz_capture(x, v)), "gini_norm": r4(C.gini(x, v) / oracle_g),
                "total": r4(x.sum())} for k, x in sc.items()}
    diffs = []
    for _ in range(N_BOOT):
        i = rng.integers(0, len(v), len(v))
        diffs.append(C.lorenz_capture(sc["BG/NBD × gama-gama"][i], v[i]) - C.lorenz_capture(sc["receita na calibração"][i], v[i]))
    dec = pd.qcut(s["clv_hold"].rank(method="first"), 10, labels=False) + 1
    deciles = s.groupby(dec).agg(pred=("clv_hold", "mean"), actual=("rev_hold", "mean")).round(1)
    return {"repeat_customers": int(n), "spearman_x_m": r4(rho),
            "spearman_ci": [r4(np.percentile(rho_b, 2.5)), r4(np.percentile(rho_b, 97.5))],
            "params": {"p": r4(g[0]), "q": r4(g[1]), "gamma": r4(g[2])}, "pop_mean_spend": r4(pop_mean),
            "obs_mean_spend": r4(rep["m"].mean()), "spend": spend,
            "revenue_actual": r4(v.sum()), "ranking": rank, "oracle_top20": r4(C.lorenz_capture(v, v)),
            "top20_diff_ci": [r4(np.percentile(diffs, 2.5)), r4(np.percentile(diffs, 97.5))],
            "deciles": {"pred": deciles["pred"].tolist(), "actual": deciles["actual"].tolist()}}


# ---------------------------------------------------------------- #084
def p084() -> dict:
    B = base()
    s = B["s"]
    F = SG.features(s)
    Z = SG.standardise(F)
    sil = SG.choose_k(Z)
    k = max(sil, key=sil.get)
    stab = {kk: SG.stability(Z, kk, n_boot=50) for kk in sorted({k, 4, 5})}
    km = SG.kmeans(Z, k)
    lab = km.labels_
    y = np.log1p(s["rev_hold"].to_numpy())
    rfm = SG.rfm_score(F)
    clv_dec = pd.qcut(s["clv_hold"].rank(method="first"), 10, labels=False)
    eta = {"pontuação RFM (13 níveis)": SG.eta_squared(rfm, y),
           f"k-means ({k} grupos)": SG.eta_squared(lab, y),
           "decis de valor esperado (BG/NBD × gama-gama)": SG.eta_squared(clv_dec, y)}
    for kk in (4, 5):
        if kk != k:
            eta[f"k-means ({kk} grupos)"] = SG.eta_squared(SG.kmeans(Z, kk).labels_, y)
    prof = (pd.DataFrame({"seg": lab, "rec": F["recency"], "freq": F["frequency"], "mon": F["monetary"],
                          "active": s["x_hold"] > 0, "rev": s["rev_hold"]})
            .groupby("seg").agg(n=("rec", "size"), recency=("rec", "median"), frequency=("freq", "median"),
                                monetary=("mon", "median"), active=("active", "mean"), revenue=("rev", "mean")))
    prof = prof.sort_values("revenue", ascending=False)
    return {"silhouette": {str(kk): r4(v) for kk, v in sil.items()}, "k_best": int(k),
            "stability": {str(kk): {"mean": r4(v.mean()), "p05": r4(np.percentile(v, 5))} for kk, v in stab.items()},
            "eta2": {kk: r4(v) for kk, v in eta.items()},
            "profiles": [{c: (r4(v) if c != "n" else int(v)) for c, v in row.items()} for _, row in prof.iterrows()]}


PARTS = {"039": p039, "081": p081, "084": p084}


def main(parts) -> None:
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for part in parts:
        t0 = time.time()
        data[f"p{part}"] = PARTS[part]()
        print(f"{part}: {time.time() - t0:.0f}s", file=sys.stderr)
    import scipy
    import sklearn
    data["versions"] = {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "scikit-learn": sklearn.__version__}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:] or list(PARTS))
