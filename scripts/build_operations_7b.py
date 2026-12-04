"""Phase 7b results → site/data/operations-7b.json  (#010, #060, #066, #096).

    python scripts/fetch_willems.py              # once: the 38 Willems chains into data/external/willems/ (not versioned)
    python scripts/build_operations_7b.py        # ≈ 6 min, deterministic (fixed seeds; HiGHS LP)

Real data: supply-chain structures, processing times, costs and demands (Willems, 2008); monthly car-part demand
(Hyndman et al., 2008); tool wear in face milling (Agogino & Goebel, 2007). Hypotheses (time to recover, cover
budgets, workloads, costs) are named in the JSON next to the numbers they produce.
"""
from __future__ import annotations

import json
import platform
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import scipy
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operations import kits as K  # noqa: E402
from operations import machining as M  # noqa: E402
from operations import networks as N  # noqa: E402
from operations.data import carparts_panel, load_milling, willems_files  # noqa: E402

OUT = ROOT / "site" / "data" / "operations-7b.json"


def r3(v, d=4):
    v = float(v)
    return None if not np.isfinite(v) else float(round(v, d))


def rl(a, d=4):
    return [r3(v, d) for v in a]


# ------------------------------------------------------------------------------------------------ #010
R_MED, R_SIG = 14.0, 0.8            # hypothesis: time to recover lognormal, median 14 days, log-sd 0.8
COVER_DAYS = 5.0                    # hypothesis: reference budget = 5 days of every stage's outflow, at rolled value
LP_MAX_STAGES = 700                 # the LP grows with stages × demand stages; the 8 largest chains are left out
SHOWCASE = ("08", "13", "20")
CHECK = ("01", "03", "08", "13", "20", "22", "26")


def chain_summary(c: N.Chain) -> dict:
    fail = c.demand == 0
    e = N.exposure(c)
    w = N.flows(c) * N.rolled_value(c)
    spend = c.cost * N.flows(c)
    out = {"name": c.name, "n": c.n, "arcs": int(sum(len(s) for s in c.succs)), "demand_stages": int(len(c.sinks)),
           "kinds": dict(Counter(c.kind))}
    m = fail
    out["single_point"] = int((e[m] >= 0.5).sum())            # stages on which half the demand value depends
    out["supply_stages"] = int(m.sum())
    if m.sum() >= 5:
        out["rho_spend_exposure"] = r3(stats.spearmanr(spend[m], e[m]).statistic, 3)
        top = e[m] >= np.quantile(e[m], 0.9)
        out["top_exposure"] = int(top.sum())
        out["top_exposure_low_spend"] = int((top & (spend[m] <= np.median(spend[m]))).sum())
    if c.n <= LP_MAX_STAGES:
        uni = np.full(c.n, COVER_DAYS)
        B = float((uni * w).sum())
        sk = np.zeros(c.n); sk[c.sinks] = 1.0; sk *= B / (sk * w).sum()
        C, lb, ub = N.optimal_cover(c, B, R_MED, R_SIG, fail)
        nf = fail.sum()
        out["loss"] = {"uniform": r3(N.expected_loss(c, uni, R_MED, R_SIG)[fail].mean()),
                       "demand_only": r3(N.expected_loss(c, sk, R_MED, R_SIG)[fail].mean()),
                       "lp_lower": r3(lb / nf), "lp": r3(ub / nf)}
        out["lp_share_demand_stages"] = r3((C * w)[c.sinks].sum() / (C * w).sum(), 3)
        out["lp_stages_with_cover"] = int((C > 0.05).sum())
        if c.n <= 260:
            out["sensitivity"] = {}
            for med in (7.0, 30.0):
                C2, lb2, ub2 = N.optimal_cover(c, B, med, R_SIG, fail)
                out["sensitivity"][str(int(med))] = {
                    "uniform": r3(N.expected_loss(c, uni, med, R_SIG)[fail].mean()),
                    "demand_only": r3(N.expected_loss(c, sk, med, R_SIG)[fail].mean()), "lp": r3(ub2 / nf)}
        out["_covers"] = (uni, sk, C)
    return out


def showcase(c: N.Chain, covers) -> dict:
    uni, sk, C = covers
    e = N.exposure(c)
    spend = c.cost * N.flows(c)
    losses = {k: N.expected_loss(c, v, R_MED, R_SIG) for k, v in (("uniform", uni), ("demand_only", sk), ("lp", C))}
    xy = c.xy - c.xy.min(0)
    return {"name": c.name, "stages": c.stages, "kind": c.kind, "x": rl(xy[:, 0], 1), "y": rl(xy[:, 1], 1),
            "L": rl(c.L, 2), "exposure": rl(e, 4), "spend_share": rl(spend / spend.sum(), 5),
            "demand": rl(c.demand, 2), "edges": [[d, s] for d in range(c.n) for s in c.succs[d]],
            "cover": {"uniform": rl(uni, 2), "demand_only": rl(sk, 2), "lp": rl(C, 2)},
            "loss": {k: rl(v, 4) for k, v in losses.items()}}


def verify_simulation(paths: dict) -> dict:
    """Closed form vs daily simulation on sampled stages of six chains, random covers of 2–8 days."""
    rng = np.random.default_rng(10)
    exact = total = 0
    worst = 0
    per = {}
    for name in CHECK:
        c = N.load_chain(paths[name])
        cov = rng.integers(2, 9, c.n).astype(float)
        cand = np.flatnonzero(c.demand == 0)
        pick = rng.choice(cand, size=min(6, len(cand)), replace=False)
        K_ = {int(j): N.tts_to(c, int(j), cov) for j in c.sinks}
        steady = int(N.simulate_disruption(c, cov, -1, 0, horizon=60)["short_days"][c.sinks].sum())
        n = ok = 0
        for i in pick:
            for R in (5, 20):
                sim = N.simulate_disruption(c, cov, int(i), R)["short_days"]
                for j, k in K_.items():
                    if np.isfinite(k[i]):
                        diff = int(sim[j]) - float(max(0.0, R - k[i]))
                        n += 1; ok += int(diff == 0); worst = max(worst, int(abs(diff)))
        per[name] = {"stages": c.n, "pairs": n, "exact": ok, "steady_state_short_days": steady}
        exact += ok; total += n
    return {"pairs": total, "exact": exact, "max_abs_diff_days": worst, "chains": per}


def part_010() -> dict:
    files = willems_files()
    paths = {p.stem: p for p in files}
    chains, show = [], {}
    totals = Counter()
    for p in files:
        c = N.load_chain(p)
        s = chain_summary(c)
        covers = s.pop("_covers", None)
        if c.name in SHOWCASE:
            show[c.name] = showcase(c, covers)
        totals["stages"] += c.n; totals["arcs"] += s["arcs"]
        chains.append(s)
        print(f"  chain {c.name}: {c.n} stages", flush=True)
    lp = [s for s in chains if "loss" in s]
    red_u = np.array([1 - s["loss"]["lp"] / s["loss"]["uniform"] for s in lp])
    red_d = np.array([1 - s["loss"]["lp"] / s["loss"]["demand_only"] for s in lp])
    gap = np.array([s["loss"]["lp"] / s["loss"]["lp_lower"] - 1 for s in lp])
    hid = [s for s in chains if "top_exposure" in s]
    return {"chains": chains, "showcase": show, "verify": verify_simulation(paths),
            "totals": {"chains": len(chains), "stages": totals["stages"], "arcs": totals["arcs"]},
            "summary": {"lp_chains": len(lp), "lp_max_stages": LP_MAX_STAGES,
                        "reduction_vs_uniform": {"median": r3(np.median(red_u), 3), "min": r3(red_u.min(), 3), "max": r3(red_u.max(), 3)},
                        "reduction_vs_demand_only": {"median": r3(np.median(red_d), 3), "min": r3(red_d.min(), 3), "max": r3(red_d.max(), 3)},
                        "lp_gap_max": r3(gap.max(), 4),
                        "rho_median": r3(np.median([s["rho_spend_exposure"] for s in hid]), 3),
                        "rho_negative_chains": int(sum(s["rho_spend_exposure"] < 0 for s in hid)),
                        "top_exposure": int(sum(s["top_exposure"] for s in hid)),
                        "top_exposure_low_spend": int(sum(s["top_exposure_low_spend"] for s in hid)),
                        "rho_chains": len(hid)},
            "hypotheses": {"R_median_days": R_MED, "R_logsd": R_SIG, "budget_cover_days": COVER_DAYS,
                           "failure": "cada estágio que não é de demanda falha uma vez, com a mesma probabilidade"}}


# ------------------------------------------------------------------------------------------------ #060
def part_060() -> dict:
    tr, te, ids = carparts_panel()
    kmax = int(max(tr.max(), te.max())) + 5
    recent = tr[:, -12:]
    nb_all = [K.tail_probs(K.nbinom_pmf(y.mean(), y.var(ddof=1), kmax)) for y in tr]
    nb_12 = [K.tail_probs(K.nbinom_pmf(y.mean(), y.var(ddof=1), kmax)) for y in recent]
    caps = [100, 250, 500, 750, 1000, 1500, 2000, 2500, 3000]
    fill = lambda s: float(K.served(s, te).sum() / te.sum())
    curves = {k: [] for k in ("greedy_39", "greedy_12", "heuristic_12", "expected_12")}
    parts = {k: [] for k in ("greedy_12", "heuristic_12")}
    _, path12 = K.greedy_kit(nb_12, max(caps))
    exp_dem = recent.mean(1).sum()
    for N_ in caps:
        g39, _ = K.greedy_kit(nb_all, N_)
        g12, _ = K.greedy_kit(nb_12, N_)
        h12 = K.heuristic_kit(recent.mean(1), N_)
        curves["greedy_39"].append(r3(fill(g39))); curves["greedy_12"].append(r3(fill(g12)))
        curves["heuristic_12"].append(r3(fill(h12))); curves["expected_12"].append(r3(path12[N_ - 1] / exp_dem))
        parts["greedy_12"].append(int((g12 > 0).sum())); parts["heuristic_12"].append(int((h12 > 0).sum()))
    # paired bootstrap over parts at N = 1000
    g12, _ = K.greedy_kit(nb_12, 1000)
    h12 = K.heuristic_kit(recent.mean(1), 1000)
    sg, sh, d = np.minimum(te, g12[:, None]).sum(1), np.minimum(te, h12[:, None]).sum(1), te.sum(1)
    rng = np.random.default_rng(60)
    boots = []
    for _ in range(2000):
        b = rng.integers(0, len(d), len(d))
        boots.append((sg[b].sum() - sh[b].sum()) / d[b].sum())
    diff = (sg.sum() - sh.sum()) / d.sum()
    # greedy = dynamic programming on random small instances
    checks = []
    for t in range(20):
        idx = rng.choice(len(nb_12), 25, replace=False)
        g = [nb_12[i][:60] for i in idx]
        for N_ in (10, 40, 80):
            checks.append(abs(K.exact_kit(g, N_) - K.greedy_kit(g, N_)[1][-1]))
    mon = te.sum(0)
    return {"n_parts": len(tr), "months": [tr.shape[1], te.shape[1]], "capacities": caps, "fill": curves,
            "parts_in_kit": parts,
            "demand_per_month": {"train_all": r3(tr.sum(0).mean(), 1), "train_last12": r3(recent.sum(0).mean(), 1),
                                 "test": r3(mon.mean(), 1)},
            "boot_1000": {"diff": r3(diff), "lo": r3(np.quantile(boots, 0.025)), "hi": r3(np.quantile(boots, 0.975))},
            "dp_check": {"instances": len(checks), "max_abs_diff": float(max(checks))}}


# ------------------------------------------------------------------------------------------------ #066 / #096
CRITERIA = (0.3, 0.45)


def wear_curves(df) -> list:
    out = []
    for case, g in df.sort_values(["case", "time"]).groupby("case"):
        ok = g.VB.notna()
        t, v = g.time[ok].to_numpy(float), g.VB[ok].to_numpy(float)
        out.append({"case": int(case), "DOC": float(g.DOC.iloc[0]), "feed": float(g.feed.iloc[0]),
                    "material": int(g.material.iloc[0]), "t": rl(t, 1), "vb": rl(v, 3),
                    "iso": rl(M.isotonic(v) if len(v) else v, 3)})
    return out


def doe(df, crit: float) -> dict:
    L = M.lives(df, crit)
    f = M.factorial(L)
    t = M.taylor(L)
    cells = M.cell_means(f)
    # volume removed per edge ∝ DOC × feed × life (speed and width fixed in the experiment)
    rng = np.random.default_rng(96)
    draws = f["beta"] + rng.multivariate_normal(np.zeros(len(f["beta"])), f["cov"], 20000) * np.sqrt(
        f["dof"] / rng.chisquare(f["dof"], (20000, 1)))       # multivariate t with the pure-error dof
    Xc = np.vstack([M.design_matrix(np.array([[r.A, r.B, r.C]]))[0] for r in cells.itertuples()])
    doc = np.where(cells.A < 0, 0.75, 1.5); feed = np.where(cells.B < 0, 0.25, 0.5)
    vol_draws = np.exp(draws @ Xc.T) * doc * feed
    vol = np.exp(cells.log_life.to_numpy()) * doc * feed
    best = np.zeros(len(cells))
    for m in (1, 2):
        sel = np.flatnonzero(np.where(cells.C < 0, 1, 2) == m)
        arg = sel[np.argmax(vol_draws[:, sel], axis=1)]
        best += np.bincount(arg, minlength=len(cells)) / len(vol_draws)
    q = stats.t.ppf(0.975, f["dof"])
    se_b_per_run = 2 * f["sigma"] / np.log(2)                 # SE of b with N runs = this / √N (balanced 2³)
    need = {str(h): int(np.ceil((q * se_b_per_run / h) ** 2)) for h in (0.25, 0.1)}
    return {"criterion": crit,
            "lives": [{"case": int(r.case), "DOC": float(r.DOC), "feed": float(r.feed), "material": int(r.material),
                       "life": r3(r.life, 2)} for r in L.itertuples()],
            "effects": {"terms": f["terms"], "beta": rl(f["beta"]), "se": rl(f["se"]), "p": rl(f["p"]),
                        "lo": rl(f["lo"]), "hi": rl(f["hi"]), "dof": f["dof"], "sigma": r3(f["sigma"]), "n": f["n"]},
            "taylor": {k: (rl(v) if isinstance(v, list) else r3(v)) for k, v in t.items() if k not in ("beta", "cov")},
            "cells": [{"DOC": float(dc), "feed": float(fd), "material": 1 if c < 0 else 2, "life": r3(np.exp(m), 2),
                       "life_lo": r3(np.exp(m - q * s), 2), "life_hi": r3(np.exp(m + q * s), 2),
                       "volume": r3(v, 3), "volume_lo": r3(np.quantile(vd, 0.025), 3),
                       "volume_hi": r3(np.quantile(vd, 0.975), 3), "p_best": r3(pb, 3)}
                      for dc, fd, c, m, s, v, vd, pb in zip(doc, feed, cells.C, cells.log_life, cells.se, vol,
                                                            vol_draws.T, best)],
            "runs_for_b_halfwidth": need}


def consumption(tf: dict, scenario: dict, rng) -> dict:
    """Tools a week for a fixed plan: life scatter only, + Taylor parameter uncertainty, + workload variability.
    Reorder point = demand quantile over the lead time; compared with a Poisson rule on the same mean."""
    feed, doc, mat = scenario["feed"], scenario["DOC"], scenario["material"]
    med = M.taylor_life(tf, feed, doc, mat)
    x = np.array([1.0, float(mat != 1), -np.log(feed), -np.log(doc)])
    se_log = float(np.sqrt(x @ tf["cov"] @ x))
    weeks, lt, sims = 52, scenario["lead_weeks"], 4000
    W = np.full(weeks, scenario["minutes_week"], float)
    out = {"median_life": r3(med, 2), "se_log_life": r3(se_log, 3), "sigma_life": r3(tf["sigma"], 3)}
    layers = {}
    for name in ("scatter", "parameter", "workload"):
        tot_lt = np.empty(sims)
        weekly = np.empty(sims)
        for s in range(sims):
            m = med * np.exp(se_log * rng.standard_normal()) if name != "scatter" else med
            w = W * np.exp(scenario["workload_cv"] * rng.standard_normal(weeks) - scenario["workload_cv"] ** 2 / 2) \
                if name == "workload" else W
            u = M.tools_used(w, m, tf["sigma"], 1, rng)[0]
            tot_lt[s] = u[10:10 + lt].sum()                    # a lead-time window after warm-up
            weekly[s] = u[10]
        layers[name] = {"mean_lt": r3(tot_lt.mean(), 2), "sd_lt": r3(tot_lt.std(ddof=1), 2),
                        "rop95": int(np.quantile(tot_lt, 0.95)), "var_ratio": r3(tot_lt.var(ddof=1) / tot_lt.mean(), 3)}
    mean_lt = layers["scatter"]["mean_lt"]
    out["layers"] = layers
    out["poisson_rop95"] = int(stats.poisson.ppf(0.95, mean_lt))
    out["deterministic"] = r3(scenario["minutes_week"] * lt / med, 2)
    out["scenario"] = scenario
    return out


def part_066_096() -> dict:
    df = load_milling()
    res = {"curves": wear_curves(df), "criteria": {}}
    for crit in CRITERIA:
        res["criteria"][str(crit)] = doe(df, crit)
    L = M.lives(df, 0.3)
    tf = M.taylor(L)
    rng = np.random.default_rng(66)
    scenarios = [
        {"label": "alto giro", "material": 2, "DOC": 1.5, "feed": 0.5, "minutes_week": 600, "lead_weeks": 2, "workload_cv": 0.2},
        {"label": "baixo giro", "material": 1, "DOC": 0.75, "feed": 0.25, "minutes_week": 90, "lead_weeks": 2, "workload_cv": 0.2},
    ]
    res["consumption"] = [consumption(tf, s, rng) for s in scenarios]
    res["n_cases"] = int(df.case.nunique()); res["n_runs"] = int(len(df))
    return res


def _plain(o):
    """numpy scalars → Python; anything else is a bug."""
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return r3(o, 6)
    raise TypeError(f"{type(o).__name__} is not JSON serializable")


def main() -> None:
    print("#010", flush=True)
    p010 = part_010()
    print("#060", flush=True)
    p060 = part_060()
    print("#066/#096", flush=True)
    p066 = part_066_096()
    out = {"p010": p010, "p060": p060, "p066": p066,
           "versions": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=_plain) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
