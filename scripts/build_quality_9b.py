"""Phase 9b: attribute control charts (#015) and sequential detection with measured run lengths (#092) on the real
pass/fail sequence of a semiconductor line (SECOM, UCI, CC BY 4.0). Writes site/data/quality-9b.json.

    python scripts/fetch_secom.py --verify
    python scripts/build_quality_9b.py [015] [092]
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

from quality import spc as Q  # noqa: E402

OUT = ROOT / "site" / "data" / "quality-9b.json"
PHASE1 = 300                 # entities used to estimate the in-control rate before monitoring starts
ARL0 = 500                   # target in-control average run length, in entities
r4 = lambda v: float(round(float(v), 4))  # noqa: E731


def load() -> pd.DataFrame:
    d = pd.read_csv(ROOT / "data" / "secom" / "secom_labels.data", sep=" ", header=None, names=["y", "ts"])
    d["ts"] = pd.to_datetime(d["ts"], format="%d/%m/%Y %H:%M:%S")
    d["fail"] = (d["y"] == 1).astype(int)
    return d


def daily(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby(d["ts"].dt.date)
    return pd.DataFrame({"n": g.size(), "d": g["fail"].sum()})


# ---------------------------------------------------------------- #015
def p015() -> dict:
    d = load()
    day = daily(d)
    c = Q.p_chart(day["n"], day["d"])
    L = Q.laney(day["n"], day["d"])
    bb = Q.fit_betabinom(day["n"], day["d"])
    runs = Q.runs_test(d["fail"].to_numpy())
    # The same charts with the rate re-estimated after the change point found in #092.
    starts = Q.segment_bernoulli(d["fail"].to_numpy())
    cp_date = d["ts"].iloc[starts[1]].date() if len(starts) > 1 else None
    after = day[[i >= cp_date for i in day.index]] if cp_date else day
    bb_after = Q.fit_betabinom(after["n"], after["d"])
    c_after = Q.p_chart(after["n"], after["d"])
    L_after = Q.laney(after["n"], after["d"])
    # Probability that a day with n entities shows ≥ 3 fails: binomial against beta-binomial.
    a, b = bb["alpha"], bb["beta"]
    n_med = int(day["n"].median())
    tail_bin = float(stats.binom.sf(2, n_med, c["pbar"]))
    tail_bb = float(stats.betabinom.sf(2, n_med, a, b))
    monthly = d.groupby(d["ts"].dt.month)["fail"].agg(["size", "sum"])
    return {"entities": int(len(d)), "fails": int(d["fail"].sum()), "days": int(len(day)),
            "first": str(d["ts"].min().date()), "last": str(d["ts"].max().date()),
            "day_size": {"median": n_med, "min": int(day["n"].min()), "max": int(day["n"].max())},
            "pbar": r4(c["pbar"]), "signals_p": int((c["p"] > c["ucl"]).sum()),
            "signals_laney": int((L["p"] > L["ucl"]).sum()), "sigma_z": r4(L["sigma_z"]),
            "betabinom": {k: (r4(v) if k != "p_value" else float(f"{v:.3g}")) for k, v in bb.items()},
            "runs": {k: (r4(v) if k != "p_value" else float(f"{v:.3g}")) for k, v in runs.items()},
            "tail3": {"n": n_med, "binomial": r4(tail_bin), "betabinomial": r4(tail_bb)},
            "after_change": {"from": str(cp_date), "days": int(len(after)), "pbar": r4(c_after["pbar"]),
                             "rho": r4(bb_after["rho"]), "p_value": float(f"{bb_after['p_value']:.3g}"),
                             "signals_p": int((c_after["p"] > c_after["ucl"]).sum()),
                             "signals_laney": int((L_after["p"] > L_after["ucl"]).sum()), "sigma_z": r4(L_after["sigma_z"])},
            "monthly": {str(m): {"n": int(r["size"]), "rate": r4(r["sum"] / r["size"])} for m, r in monthly.iterrows()},
            "chart": {"t": [str(x) for x in day.index], "n": day["n"].astype(int).tolist(), "p": [r4(v) for v in c["p"]],
                      "ucl": [r4(v) for v in c["ucl"]], "ucl_laney": [r4(v) for v in L["ucl"]]}}


# ---------------------------------------------------------------- #092
def p092() -> dict:
    d = load()
    y = d["fail"].to_numpy()
    day = daily(d)
    bb = Q.fit_betabinom(day["n"], day["d"])
    rho = bb["rho"]
    # Retrospective: where did the rate change?
    starts = Q.segment_bernoulli(y)
    segs = [{"start": str(d["ts"].iloc[s].date()), "entities": int(e - s), "rate": r4(y[s:e].mean())}
            for s, e in zip(starts, starts[1:] + [len(y)])]
    # Run lengths at the overall rate (design study), in entities.
    p0 = float(y.mean())
    t0 = time.time()
    h_c = Q.calibrate("cusum", p0, 2 * p0, ARL0)
    lam = 0.05
    h_e = Q.calibrate("ewma", p0, 2 * p0, ARL0, lam=lam, lo=p0, hi=0.6)
    sizes = day["n"].to_numpy()
    k_sh = Q.calibrate_shewhart(p0, sizes, ARL0)
    mults = [1.0, 1.5, 2.0, 3.0]
    table = {}
    for m in mults:
        pt = min(m * p0, 0.99)
        table[str(m)] = {
            "CUSUM de Bernoulli": Q.arl("cusum", pt, p0, 2 * p0, h_c, n_rep=2000, length=6000, seed=1),
            "EWMA de Bernoulli (λ = 0,05)": Q.arl("ewma", pt, p0, 2 * p0, h_e, lam=lam, n_rep=2000, length=6000, seed=1),
            "Carta p diária (3σ)": Q.shewhart_daily_arl(pt, p0, sizes, n_rep=2000, seed=1),
            "Carta p diária (calibrada)": Q.shewhart_daily_arl(pt, p0, sizes, n_rep=2000, seed=1, k=k_sh),
        }
    overdisp = {
        "CUSUM de Bernoulli": Q.arl("cusum", p0, p0, 2 * p0, h_c, n_rep=2000, length=6000, rho=rho, seed=2),
        "EWMA de Bernoulli (λ = 0,05)": Q.arl("ewma", p0, p0, 2 * p0, h_e, lam=lam, n_rep=2000, length=6000, rho=rho, seed=2),
        "Carta p diária (3σ)": Q.shewhart_daily_arl(p0, p0, sizes, n_rep=2000, seed=2, rho=rho),
        "Carta p diária (calibrada)": Q.shewhart_daily_arl(p0, p0, sizes, n_rep=2000, seed=2, rho=rho, k=k_sh),
    }
    print(f"  092 run lengths: {time.time() - t0:.0f}s", file=sys.stderr)
    clean = lambda r: {k: r4(v) for k, v in r.items()}  # noqa: E731
    table = {m: {k: clean(v) for k, v in row.items()} for m, row in table.items()}
    overdisp = {k: clean(v) for k, v in overdisp.items()}
    # Prospective monitoring: phase I = first entities, then two one-sided CUSUMs.
    p_I = float(y[:PHASE1].mean())
    h_up = Q.calibrate("cusum", p_I, 2 * p_I, ARL0)
    h_lo = Q.calibrate("cusum", p_I, p_I / 2, ARL0)
    s_up, sig_up = Q.cusum_with_restart(y[PHASE1:], p_I, 2 * p_I, h_up)
    s_lo, sig_lo = Q.cusum_with_restart(y[PHASE1:], p_I, p_I / 2, h_lo)
    cp = starts[1] if len(starts) > 1 else None
    first_lo = PHASE1 + sig_lo[0] if sig_lo else None
    # After the improvement is confirmed, re-baseline on the next PHASE1 entities and watch for deterioration.
    rb = first_lo + 1 if first_lo is not None else PHASE1
    p_II = float(y[rb:rb + PHASE1].mean())
    h_II = Q.calibrate("cusum", p_II, 2 * p_II, ARL0)
    s_II, sig_II = Q.cusum_with_restart(y[rb + PHASE1:], p_II, 2 * p_II, h_II)
    ts = d["ts"].dt.strftime("%Y-%m-%d %H:%M")
    mon = {"phase1_entities": PHASE1, "phase1_end": ts.iloc[PHASE1 - 1], "p_phase1": r4(p_I),
           "h_up": r4(h_up), "h_low": r4(h_lo), "change_point": ts.iloc[cp] if cp is not None else None,
           "change_index": int(cp) if cp is not None else None,
           "first_low_signal": ts.iloc[first_lo] if first_lo is not None else None,
           "delay_entities": int(first_lo - cp) if (first_lo is not None and cp is not None) else None,
           "up_signals": [ts.iloc[PHASE1 + t] for t in sig_up],
           "rebaseline_start": ts.iloc[rb], "p_rebaseline": r4(p_II), "h_rebaseline": r4(h_II),
           "rebaseline_signals": [ts.iloc[rb + PHASE1 + t] for t in sig_II]}
    # Chart series: lower CUSUM from phase I (entity index) and the re-baselined upper CUSUM.
    chart = {"i_low": list(range(PHASE1, len(y))), "s_low": [r4(v) for v in s_lo],
             "i_II": list(range(rb + PHASE1, len(y))), "s_II": [r4(v) for v in s_II],
             "dates": ts.str.slice(0, 10).tolist(), "fails": np.where(y == 1)[0].tolist()}
    return {"entities": int(len(y)), "p0": r4(p0), "target_arl0": ARL0, "h_cusum": r4(h_c), "h_ewma": r4(h_e), "k_shewhart": r4(k_sh),
            "lambda": lam, "rho": r4(rho), "segments": segs, "arl": table, "arl0_overdispersed": overdisp,
            "monitoring": mon, "chart": chart}


PARTS = {"015": p015, "092": p092}


def main(parts) -> None:
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for part in parts:
        t0 = time.time()
        data[f"p{part}"] = PARTS[part]()
        print(f"{part}: {time.time() - t0:.0f}s", file=sys.stderr)
    import scipy
    data["versions"] = {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:] or list(PARTS))
