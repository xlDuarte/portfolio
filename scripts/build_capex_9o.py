"""Phase 9o: reference-class forecasting of construction cost growth (#021) on the real construction and real-property
repair contracts (PSC Y and Z) of the US Department of the Interior, awarded FY2016–2021 (USAspending, public domain).
Growth at 1, 2 and 4 years after award, the uplift that a P50/P80/P90 budget needs, an out-of-time test (uplifts from
FY2016–2018 applied to FY2019–2021), uplift by contract size, the contingency for a whole portfolio and schedule growth.
Writes site/data/capex-9o.json.

    python scripts/fetch_hf.py fetch usaspending-interior
    python scripts/build_capex_9o.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import spearmanr
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from capex import reference as C  # noqa: E402

DATA = ROOT / "data" / "external" / "hf" / "usaspending-interior" / "contracts"
OUT = ROOT / "site" / "data" / "capex-9o.json"
COLUMNS = ["contract_award_unique_key", "modification_number", "action_date", "action_date_fiscal_year",
           "product_or_service_code", "base_and_all_options_value", "award_type",
           "period_of_performance_start_date", "period_of_performance_current_end_date"]
CAL, TEST = (2016, 2018), (2019, 2021)
QS = (0.5, 0.8, 0.9)
DATA_END = pd.Timestamp("2025-09-30")
SEED = 21
GROUPS = {"Y": "Construção de estruturas", "Z": "Manutenção, reforma e reparo de imóveis"}
TYPES = {"DEFINITIVE CONTRACT": "Contrato", "DELIVERY ORDER": "Ordem sob contrato-quadro", "PURCHASE ORDER": "Ordem de compra"}
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 4))  # noqa: E731


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method="wilson")
    return [r4(lo), r4(hi)]


def load() -> pd.DataFrame:
    files = sorted(glob.glob(str(DATA / "fiscal_year=*" / "agency=014" / "part.parquet")))
    if not files:
        raise SystemExit("run: python scripts/fetch_hf.py fetch usaspending-interior")
    d = pd.concat([pq.read_table(f, columns=COLUMNS).to_pandas() for f in files], ignore_index=True)
    return d[d["award_type"].notna()]


def growth_summary(z: pd.DataFrame) -> dict:
    out = {}
    for h in (1, 2, 4):
        g = z[f"g{h}"]
        out[f"g{h}"] = {"q": {str(q): r4(g.quantile(q)) for q in (0.1, 0.25, 0.5, 0.75, 0.8, 0.9, 0.95)},
                        "mean": r4(g.mean()), "weighted": r4((z["value"] * g).sum() / z["value"].sum())}
    g = z["g4"]
    out["shares"] = {"unchanged": r4((g.sub(1).abs() <= 0.005).mean()), "up10": r4((g > 1.10).mean()),
                     "up25": r4((g > 1.25).mean()), "down": r4((g < 0.995).mean())}
    grew = z[z["g4"] > 1.005]
    extra = lambda h: (grew["value"] * (grew[f"g{h}"] - 1)).sum()  # noqa: E731
    out["timing"] = {"by_1y": r4(extra(1) / extra(4)), "by_2y": r4(extra(2) / extra(4))}
    edges = np.round(np.arange(0.80, 1.6001, 0.02), 2)
    out["hist"] = {"edges": edges.tolist(), "counts": np.histogram(g, edges)[0].tolist(),
                   "below": int((g < edges[0]).sum()), "above": int((g > edges[-1]).sum())}
    groups = []
    for k, gz in z.groupby("group"):
        groups.append({"group": GROUPS[k], "n": int(len(gz)), "p50": r4(gz["g4"].quantile(0.5)),
                       "p80": r4(gz["g4"].quantile(0.8)), "p90": r4(gz["g4"].quantile(0.9)),
                       "weighted": r4((gz["value"] * gz["g4"]).sum() / gz["value"].sum())})
    types = []
    for k, gz in z.groupby("award_type"):
        types.append({"type": TYPES.get(k, k), "n": int(len(gz)), "p50": r4(gz["g4"].quantile(0.5)),
                      "p80": r4(gz["g4"].quantile(0.8)), "p90": r4(gz["g4"].quantile(0.9)),
                      "median_value": r4(gz["value"].median())})
    out["groups"], out["types"] = groups, types
    return out


def out_of_time(z: pd.DataFrame) -> dict:
    cal, tst = z[z["fy"].between(*CAL)], z[z["fy"].between(*TEST)]
    edges = cal["value"].quantile([0.25, 0.5, 0.75]).values
    sc, st = C.size_class(cal["value"], edges), C.size_class(tst["value"], edges)
    rows = []
    for q in QS:
        u = C.uplift(cal["g4"], q)
        lo, hi = C.uplift_ci(cal["g4"], q, seed=SEED)
        k = int((tst["g4"] <= u).sum())
        rows.append({"q": q, "uplift": r4(u), "ci": [r4(lo), r4(hi)], "coverage": r4(k / len(tst)), "coverage_ci": wilson(k, len(tst))})
    sizes = []
    for s in range(4):
        c, t = cal["g4"].values[sc == s], tst["g4"].values[st == s]
        own = C.uplift(c, 0.8)
        pooled = C.uplift(cal["g4"], 0.8)
        sizes.append({"size": s, "range": [r4(cal["value"].values[sc == s].min()), r4(cal["value"].values[sc == s].max())],
                      "n_cal": int(len(c)), "n_test": int(len(t)), "own_p80": r4(own),
                      "own_cov": r4((t <= own).mean()), "own_cov_ci": wilson(int((t <= own).sum()), len(t)),
                      "pooled_cov": r4((t <= pooled).mean()), "pooled_cov_ci": wilson(int((t <= pooled).sum()), len(t))})
    # pinball loss, pooled against size-specific uplifts, with a paired bootstrap over test contracts
    y = tst["g4"].values
    pin = {}
    rng = np.random.default_rng(SEED)
    for tau in (0.8, 0.9):
        qp = np.full(len(y), C.uplift(cal["g4"], tau))
        qc = np.array([C.uplift(cal["g4"].values[sc == s], tau) for s in st])
        lp = np.maximum(tau * (y - qp), (tau - 1) * (y - qp))
        lc = np.maximum(tau * (y - qc), (tau - 1) * (y - qc))
        diffs = [(lp[i] - lc[i]).mean() for i in (rng.integers(0, len(y), len(y)) for _ in range(2000))]
        pin[str(tau)] = {"pooled": r4(lp.mean()), "by_size": r4(lc.mean()), "gain": r4((lp - lc).mean()),
                         "gain_ci": [r4(np.quantile(diffs, 0.025)), r4(np.quantile(diffs, 0.975))]}
    # portfolio contingency for the FY2019–2021 programme
    actual = float((tst["value"] * tst["g4"]).sum() / tst["value"].sum())
    naive = C.portfolio_ratio(tst["value"].values, np.zeros(len(tst)), {0: cal["g4"].values}, seed=SEED)
    sized = C.portfolio_ratio(tst["value"].values, st, {s: cal["g4"].values[sc == s] for s in range(4)}, seed=SEED)
    port = {"contracts": int(len(tst)), "value": r4(tst["value"].sum()), "actual": r4(actual),
            "naive": {str(q): r4(np.quantile(naive, q)) for q in QS}, "naive_rank": r4((naive <= actual).mean()),
            "by_size": {str(q): r4(np.quantile(sized, q)) for q in QS}, "by_size_rank": r4((sized <= actual).mean()),
            "per_contract_p80": r4(C.uplift(cal["g4"], 0.8))}
    rho = spearmanr(z["value"], z["g4"]).statistic
    return {"cal": {"years": list(CAL), "n": int(len(cal))}, "test": {"years": list(TEST), "n": int(len(tst))},
            "uplifts": rows, "sizes": sizes, "pinball": pin, "portfolio": port, "size_spearman": r4(rho)}


def schedule(z: pd.DataFrame) -> dict:
    s = z[z["fy"] <= 2019].dropna(subset=["start", "end_at_award", "end_last"])
    planned = (s["end_at_award"] - s["start"]).dt.days
    s = s[planned >= 30]
    ratio = (s["end_last"] - s["start"]).dt.days / planned[planned >= 30]
    return {"n": int(len(s)), "q": {str(q): r4(ratio.quantile(q)) for q in (0.5, 0.8, 0.9)},
            "extended": r4((ratio > 1.005).mean()), "open": r4((s["end_last"] > DATA_END).mean()),
            "spearman_cost": r4(spearmanr(ratio, s["g4"]).statistic),
            "cost_up_when_extended": r4(s.loc[ratio > 1.005, "g4"].median()),
            "cost_up_when_on_time": r4(s.loc[ratio <= 1.005, "g4"].median())}


def main() -> None:
    d = load()
    z = C.contracts(d)
    data = {"p021": {"rows": {"contracts": int(len(z)), "value": r4(z["value"].sum()),
                              "by_group": {GROUPS[k]: int(v) for k, v in z["group"].value_counts().items()},
                              "years": [int(z["fy"].min()), int(z["fy"].max())], "min_value": 150_000, "horizon": 4},
                     "growth": growth_summary(z), "oot": out_of_time(z), "schedule": schedule(z)},
            "versions": {"numpy": np.__version__, "pandas": pd.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
