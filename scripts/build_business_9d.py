"""Phase 9d: diffusion of electric cars (#011, IEA, CC BY 4.0), digit tests and bunching in a real sales ledger
(#038) and monetary-unit sampling (#085), both on Online Retail II invoices (UCI, CC BY 4.0).
Writes site/data/business-9d.json.

    python scripts/fetch_iea_ev.py --verify
    python scripts/fetch_online_retail.py --verify
    python scripts/build_business_9d.py [011] [038] [085]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adoption import audit as A  # noqa: E402
from adoption import diffusion as D  # noqa: E402

OUT = ROOT / "site" / "data" / "business-9d.json"
r4 = lambda v: float(round(float(v), 4))  # noqa: E731


def ev_shares() -> pd.DataFrame:
    d = pd.read_csv(ROOT / "data" / "iea-ev" / "ev_sales_cars_historical.csv")
    s = d[(d["parameter"] == "EV sales share") & (d["powertrain"] == "EV")]
    return s.pivot_table(index="year", columns="region", values="value") / 100


def invoices() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data" / "online-retail" / "invoices.csv.gz", parse_dates=["timestamp"])


# ---------------------------------------------------------------- #011
def p011() -> dict:
    s = ev_shares()
    regions = [r for r in s.columns if s[r].max() >= 0.10 and s[r].notna().sum() >= 10]
    origins = range(2016, 2021)
    rows = []
    for r in regions:
        x = s[r].dropna()
        x = x[x > 0]
        for o in origins:
            tr = x[x.index <= o]
            if len(tr) < 5:
                continue
            for m in D.MODELS:
                f = D.forecast(m, tr.index.to_numpy(), tr.to_numpy(), np.arange(o + 1, o + 4))
                for h in (1, 2, 3):
                    if o + h in x.index:
                        rows.append((r, o, m, h, 100 * abs(f[h - 1] - x[o + h])))
    E = pd.DataFrame(rows, columns=["region", "origin", "model", "h", "err"])
    mae = E.groupby(["model", "h"])["err"].mean().unstack()
    # Region-cluster bootstrap of the MAE difference against the logistic with ceiling 1, at h = 3.
    ref = "logística (teto 100 %)"
    rng = np.random.default_rng(11)
    regs = np.array(sorted(E["region"].unique()))
    by = {m: E[(E["model"] == m) & (E["h"] == 3)].set_index(["region", "origin"])["err"] for m in D.MODELS}
    diff_ci = {}
    for m in D.MODELS:
        if m == ref:
            continue
        d = (by[m] - by[ref]).groupby(level=0).agg(["sum", "size"])
        boots = []
        for _ in range(2000):
            pick = rng.choice(regs, len(regs))
            sub = d.loc[pick]
            boots.append(sub["sum"].sum() / sub["size"].sum())
        diff_ci[m] = {"diff": r4((by[m] - by[ref]).mean()), "ci": [r4(np.percentile(boots, 2.5)), r4(np.percentile(boots, 97.5))]}
    # Ceiling identifiability: the free-ceiling estimate against the last observed share.
    ceil = {}
    for r in regions:
        x = s[r].dropna()
        x = x[x > 0]
        m_hat = D.fit("logística (teto livre)", x.index.to_numpy(), x.to_numpy())[2]
        ceil[r] = {"last": r4(x.iloc[-1]), "ceiling": r4(m_hat)}
    near = float(np.mean([v["ceiling"] < 1.25 * v["last"] for v in ceil.values()]))
    # Norway: the ceiling estimated with data up to successive years.
    nor = s["Norway"].dropna()
    nor_path = {}
    for o in range(2014, 2024):
        tr = nor[nor.index <= o]
        b = D.bootstrap("logística (teto livre)", tr.index.to_numpy(), tr.to_numpy(), [o + 1], n_boot=200, seed=o)
        nor_path[str(o)] = {"ceiling": r4(b["theta"][2]), "lo": r4(np.percentile(b["ceil"], 10)),
                            "hi": r4(np.percentile(b["ceil"], 90)), "last": r4(tr.iloc[-1])}
    # Projections to 2030 with the logistic of ceiling 1 (80 % residual-bootstrap band), for selected regions.
    years = np.arange(2024, 2031)
    proj = {}
    for r in ["World", "China", "Europe", "USA", "Brazil"]:
        x = s[r].dropna()
        x = x[x > 0]
        b = D.bootstrap(ref, x.index.to_numpy(), x.to_numpy(), years, n_boot=400, seed=7)
        bf = D.bootstrap("logística (teto livre)", x.index.to_numpy(), x.to_numpy(), years, n_boot=400, seed=7)
        proj[r] = {"t": x.index.astype(int).tolist(), "s": [r4(v) for v in x], "years": years.tolist(),
                   "mid": [r4(v) for v in b["mid"]], "lo": [r4(v) for v in b["lo"]], "hi": [r4(v) for v in b["hi"]],
                   "free_mid": [r4(v) for v in bf["mid"]], "free_ceiling": r4(bf["theta"][2]),
                   "k": r4(b["theta"][0]), "t_half": r4(b["theta"][1]),
                   "fitted_last": r4(D.f_logistic(float(x.index[-1]), b["theta"][0], b["theta"][1]))}
    return {"regions": regions, "n_regions": len(regions), "origins": [min(origins), max(origins)],
            "n_forecasts": int(len(E) / len(D.MODELS)),
            "mae": {m: {str(h): r4(mae.loc[m, h]) for h in (1, 2, 3)} for m in D.MODELS},
            "diff_vs_logistic_h3": diff_ci, "ceiling": ceil, "ceiling_near_last_share": r4(near),
            "norway": nor_path, "projections": proj}


# ---------------------------------------------------------------- #038
def p038() -> dict:
    inv = invoices()
    x = inv["revenue"].to_numpy()
    t1 = A.digit_test(x, 1)
    t2 = A.digit_test(x, 2)
    l2 = A.last_two_test(x)
    top = np.argsort(-(t2["observed"] - t2["expected"]))[:5]
    uk = inv["country"] == "United Kingdom"
    b_all = A.bunching(x, 300)
    b_uk = A.bunching(inv.loc[uk, "revenue"].to_numpy(), 300)
    b_non = A.bunching(inv.loc[~uk, "revenue"].to_numpy(), 300)
    placebo_th = list(range(150, 1550, 50))
    placebo = {th: A.bunching(x, th)["excess_ratio"] for th in placebo_th if th != 300}
    # Without the bunching window, does the ledger conform?
    keep = ~((x >= 290) & (x < 340))
    t1_wo = A.digit_test(x[keep], 1)
    # Simulated manipulation on the real ledger: k invoices just below a £1,000 approval limit (uniform 950–999.99).
    rng = np.random.default_rng(38)
    null_below = np.array([A.bunching(x, th, exclude=(-50.0, 0.0))["excess_ratio"] for th in placebo_th if th != 300])
    crit = float(np.percentile(null_below, 95))
    base_two = t2["observed"][85:90].sum()       # digits 95–99
    exp_two = t2["expected"][85:90].sum()
    power = {}
    for k in (25, 50, 100, 200, 400):
        hits_b = hits_z = 0
        reps = 100
        for _ in range(reps):
            xi = np.concatenate([x, rng.uniform(950, 999.99, k)])
            if A.bunching(xi, 1000, exclude=(-50.0, 0.0))["excess_ratio"] > crit:
                hits_b += 1
            t = A.digit_test(xi, 2)
            p = t["observed"][85:90].sum()
            z = (p - exp_two) / np.sqrt(exp_two * (1 - exp_two) / t["n"])
            if z > 3:
                hits_z += 1
        power[str(k)] = {"share": r4(k / len(x)), "bunching": r4(hits_b / reps), "benford_95_99": r4(hits_z / reps)}
    pack = lambda b: {"edges": [r4(v) for v in b["edges"]], "counts": b["counts"].astype(int).tolist(),  # noqa: E731
                      "cf": [r4(v) for v in b["counterfactual"]], "excess": r4(b["excess"]),
                      "ratio": r4(b["excess_ratio"])}
    return {"invoices": int(len(x)), "first": {k: (r4(v) if np.isscalar(v) and not isinstance(v, str) else v)
                                               for k, v in t1.items() if k in ("n", "mad", "chi2", "df", "verdict")},
            "first_obs": [r4(v) for v in t1["observed"]], "first_exp": [r4(v) for v in t1["expected"]],
            "two": {"mad": r4(t2["mad"]), "verdict": t2["verdict"], "chi2": r4(t2["chi2"])},
            "two_top": [{"digits": int(10 + i), "obs": r4(t2["observed"][i]), "exp": r4(t2["expected"][i]),
                         "z": r4(t2["z"][i])} for i in top],
            "last_two": {"chi2": r4(l2["chi2"]), "p_value": float(f"{l2['p_value']:.3g}"), "share_00": r4(l2["share_00"])},
            "first_without_window": {"mad": r4(t1_wo["mad"]), "verdict": t1_wo["verdict"]},
            "bunching": {"all": pack(b_all), "uk": pack(b_uk), "non_uk": pack(b_non),
                         "uk_share": r4(uk.mean()),
                         "placebo_max": r4(max(placebo.values())), "placebo_p95": r4(np.percentile(list(placebo.values()), 95))},
            "injection": {"limit": 1000, "crit": r4(crit), "base_95_99": r4(base_two), "exp_95_99": r4(exp_two),
                          "power": power}}


# ---------------------------------------------------------------- #085
def p085(reps: int = 500) -> dict:
    inv = invoices()
    bv = inv["revenue"].to_numpy()
    BV = float(bv.sum())
    rng = np.random.default_rng(85)
    out = {"items": int(len(bv)), "book": r4(BV), "top1pct_share": r4(np.sort(bv)[::-1][: len(bv) // 100].sum() / BV)}
    designs = {}
    for tm_share, exp_share in ((0.02, 0.0), (0.02, 0.005)):
        TM = tm_share * BV
        n = A.mus_sample_size(BV, TM, expected=exp_share * BV)
        levels = [0.0, 0.005, 0.01, 0.02, 0.03, 0.04]
        res = {}
        for pattern in ("concentrado", "espalhado"):
            res[pattern] = {}
            for lv in levels:
                rej_m = rej_s = 0
                uml_ratio = []
                for _ in range(reps):
                    mis = np.zeros(len(bv))
                    target = lv * BV
                    if target > 0:
                        if pattern == "concentrado":      # fictitious large invoices: 100 % taint on items > £2 000
                            idx = rng.permutation(np.where(bv > 2000)[0])
                            c = np.cumsum(bv[idx])
                            take = idx[: int(np.searchsorted(c, target)) + 1]
                            mis[take] = bv[take]
                        else:                             # pricing errors: 20 % taint on random items
                            idx = rng.permutation(len(bv))
                            c = np.cumsum(0.2 * bv[idx])
                            take = idx[: int(np.searchsorted(c, target)) + 1]
                            mis[take] = 0.2 * bv[take]
                    sel = A.mus_select(bv, n, rng)
                    uml = A.stringer_uml(BV, n, mis[sel] / bv[sel])
                    rej_m += uml > TM
                    uml_ratio.append(uml / BV)
                    rej_s += A.srs_upper(bv, mis, n, rng) > TM
                res[pattern][str(lv)] = {"mus_reject": r4(rej_m / reps), "srs_reject": r4(rej_s / reps),
                                         "uml_mean": r4(np.mean(uml_ratio))}
        designs[f"TM {tm_share:.0%}, erro esperado {exp_share:.1%}"] = {
            "tolerable_share": tm_share, "expected_share": exp_share, "tolerable": r4(TM), "n": n,
            "interval": r4(BV / n), "results": res}
    out["designs"] = designs
    out["reps"] = reps
    return out


PARTS = {"011": p011, "038": p038, "085": p085}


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
