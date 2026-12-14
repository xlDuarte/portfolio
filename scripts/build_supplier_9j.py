"""Phase 9j: supplier scorecard (#091) — Olist sellers as suppliers, late handover to the carrier, risk adjustment,
funnel plots with overdispersion, empirical Bayes shrinkage and out-of-time validation (2017 → 2018).
Olist data: CC BY-NC-SA 4.0, fetch-only; the site publishes aggregates, no seller identifiers.
Writes site/data/supplier-9j.json.

    python scripts/fetch_hf.py fetch olist
    python scripts/build_supplier_9j.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from supplier import scorecard as S  # noqa: E402

OUT = ROOT / "site" / "data" / "supplier-9j.json"
PERIOD_A = ("2017-01-01", "2018-01-01")
PERIOD_B = ("2018-01-01", "2018-09-01")
MIN_E_B = 3.0          # sellers in the validation need at least 3 expected late handovers in 2018
SEED = 91


def r4(v):
    if isinstance(v, dict):
        return {str(k): r4(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [r4(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return None if not np.isfinite(v) else float(round(float(v), 4))
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def period(d, a, b):
    t = d["order_purchase_timestamp"]
    return d[(t >= pd.Timestamp(a)) & (t < pd.Timestamp(b))].reset_index(drop=True)


def deviance(O, E, pred):
    mu = E * np.clip(pred, 1e-3, None)
    return float(2 * np.sum(np.where(O > 0, O * np.log(np.where(O > 0, O, 1) / mu), 0.0) - (O - mu)))


def main() -> None:
    d, log = S.orders()
    A, B = period(d, *PERIOD_A), period(d, *PERIOD_B)
    pA, pB = S.expected(A), S.expected(B)
    sA, sB = S.by_seller(A, pA), S.by_seller(B, pB)
    odA, odB = S.overdispersion(sA), S.overdispersion(sB)
    a = S.fit_gamma_poisson(sA["O"], sA["E"])
    sA = sA.join(S.posterior(sA["O"], sA["E"], a))
    sA["p"] = S.poisson_p(sA["O"], sA["E"])
    sA["q"] = S.bh(sA["p"].to_numpy())
    flags = {"p < 0,05 sem correção": sA["p"] < 0.05, "Benjamini–Hochberg, q < 0,10": sA["q"] < 0.10,
             "Bayes empírico, P(razão > 1,5) > 0,9": sA["p_bad"] > 0.9}
    flag_counts = {k: {"n": int(f.sum()), "small": int((f & (sA["n"] < 10)).sum())} for k, f in flags.items()}

    # funnel for 2017 (sellers with at least one expected late handover)
    f = sA[sA["E"] >= 0.5]
    grid = np.unique(np.round(np.geomspace(0.5, f["E"].max() * 1.05, 80), 3))
    lim = {}
    for lev, key in ((0.95, "95"), (0.998, "998")):
        lo, hi = S.funnel_limits(grid, lev)
        lim[key] = {"lo": lo.tolist(), "hi": hi.tolist()}
    lo, hi = S.funnel_limits(grid, 0.998, phi=odA["phi"])
    lim["998_phi"] = {"lo": lo.tolist(), "hi": hi.tolist()}
    tau = np.sqrt(odA["tau2"])
    z = stats.norm.ppf(0.999)
    lim["998_tau"] = {"lo": np.exp(-z * np.sqrt(1 / grid + odA["tau2"])).tolist(),
                      "hi": np.exp(z * np.sqrt(1 / grid + odA["tau2"])).tolist()}
    outside = {"998": int((f["ratio"] > np.interp(f["E"], grid, lim["998"]["hi"])).sum()),
               "998_phi": int((f["ratio"] > np.interp(f["E"], grid, lim["998_phi"]["hi"])).sum()),
               "998_tau": int((f["ratio"] > np.interp(f["E"], grid, lim["998_tau"]["hi"])).sum())}
    points = {"E": f["E"].round(3).tolist(), "ratio": f["ratio"].round(4).tolist(),
              "eb": f["post_mean"].round(4).tolist()}

    # out-of-time validation: 2017 estimates predict the 2018 ratio
    j = sA.join(sB[["O", "E", "n"]], rsuffix="_B", how="inner")
    j = j[j["E_B"] >= MIN_E_B]
    O, E, y = j["O_B"].to_numpy(float), j["E_B"].to_numpy(float), (j["O_B"] / j["E_B"]).to_numpy()
    preds = {"razão bruta de 2017": j["ratio"].to_numpy(), "Bayes empírico de 2017": j["post_mean"].to_numpy(),
             "todos iguais à média (razão 1)": np.ones(len(j))}
    val = []
    for k, pr in preds.items():
        val.append({"pred": k, "deviance": deviance(O, E, pr), "wmse": float(np.average((y - pr) ** 2, weights=E)),
                    "spearman": float(stats.spearmanr(pr, y).correlation) if np.ptp(pr) > 0 else None})
    rng = np.random.default_rng(SEED)
    diffs = []
    for _ in range(2000):
        s = rng.integers(0, len(j), len(j))
        w = E[s]
        diffs.append(np.average((y[s] - preds["razão bruta de 2017"][s]) ** 2, weights=w)
                     - np.average((y[s] - preds["Bayes empírico de 2017"][s]) ** 2, weights=w))
    gain = {"mean": float(np.mean(diffs)), "ci": [float(np.quantile(diffs, .025)), float(np.quantile(diffs, .975))]}
    follow = []
    for k, fl in flags.items():
        fj = fl.reindex(j.index).fillna(False).to_numpy()
        follow.append({"rule": k, "flagged": int(fj.sum()),
                       "ratio_A_flagged": float(j["O"].to_numpy()[fj].sum() / j["E"].to_numpy()[fj].sum()) if fj.any() else None, "ratio_B_flagged": float(O[fj].sum() / E[fj].sum()) if fj.any() else None,
                       "ratio_B_others": float(O[~fj].sum() / E[~fj].sum()),
                       "share_worse": float(np.mean(y[fj] > 1)) if fj.any() else None})

    # top 10 by raw ratio vs by EB (no identifiers)
    def top(col):
        t = sA[sA["E"] >= 0.5].sort_values(col, ascending=False).head(10)
        return [{"n": int(r.n), "O": int(r.O), "E": float(r.E), "ratio": float(r.ratio), "eb": float(r.post_mean),
                 "lo": float(r.post_lo), "hi": float(r.post_hi), "p_bad": float(r.p_bad)} for r in t.itertuples()]
    import scipy
    import sklearn
    data = {"p091": r4({
        "data": log, "periods": {"A": PERIOD_A, "B": PERIOD_B},
        "A": {"orders": int(len(A)), "late": float(A["late"].mean()), "sellers": int(len(sA))},
        "B": {"orders": int(len(B)), "late": float(B["late"].mean()), "sellers": int(len(sB))},
        "overdispersion": {"A": odA, "B": odB}, "gamma_shape": a,
        "flags": flag_counts, "funnel": {"grid": grid.tolist(), "limits": lim, "points": points, "outside": outside},
        "validation": {"n": int(len(j)), "min_E_B": MIN_E_B, "rows": val, "gain_wmse": gain, "follow": follow},
        "top_raw": top("ratio"), "top_eb": top("post_mean")}),
        "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                     "scikit-learn": sklearn.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
