"""Phase 9e: residual value of a fleet (#022). Part A: depreciation of electric and combustion models from 2026 used-car
asking prices (Cars.com listings, fetch-only). Part B: battery capacity fade versus charge throughput at 40 °C and at
room temperature (NASA randomized battery usage, CC BY 4.0). Writes site/data/fleet-9e.json.

    python scripts/fetch_hf.py fetch usa-used-cars     # 139 MB, not versioned
    python scripts/fetch_nasa_rw.py --verify
    python scripts/build_fleet_9e.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fleet import battery as BT  # noqa: E402
from fleet import depreciation as DP  # noqa: E402

OUT = ROOT / "site" / "data" / "fleet-9e.json"
LISTINGS = ROOT / "data" / "external" / "hf" / "usa-used-cars" / "usa_used_cars_carscom_1_6m.parquet"
COLS = ["make", "model", "trim", "year", "price_usd", "mileage_miles", "fuel", "stock_type", "vin", "first_seen_at"]
MAIN_AGES = (0, 5)
PAIRS = [("Hyundai IONIQ 5", "Hyundai Tucson"), ("Volkswagen ID.4", "Volkswagen Tiguan"),
         ("Ford Mustang Mach-E", "Ford Escape")]
r4 = lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else float(round(float(v), 4))  # noqa: E731


def pct_ci(x: float, se: float) -> list[float]:
    return [r4(DP.pct(x + 1.96 * se)), r4(DP.pct(x - 1.96 * se))]


def fits_block(d: pd.DataFrame) -> dict:
    f = DP.fit_all(d)
    f["pct"] = DP.pct(f["combined"])
    rows = []
    for r in f.itertuples():
        rows.append({"name": r.name, "segment": r.segment, "fuel": r.fuel_group, "n": r.n, "r2": r.r2,
                     "trims": r.trims, "pct": r4(r.pct), "ci": pct_ci(r.combined, r.se_combined),
                     "pct_age": r4(DP.pct(r.b_age)), "pct_10k": r4(DP.pct(r.c_miles)),
                     "corr": r.corr_age_miles, "mean_age": r.mean_age, "median_price": r4(r.median_price)})
    contrast = DP.group_contrast(f, "pct")
    suv = DP.group_contrast(f[f["segment"] == "SUV compacto"], "pct")
    by = {r["name"]: r for r in rows}
    pairs = []
    for ev, ice in PAIRS:
        a, b = f.set_index("name").loc[ev], f.set_index("name").loc[ice]
        diff = DP.pct(a["combined"]) - DP.pct(b["combined"])
        se = 100 * np.sqrt((np.exp(a["combined"]) * a["se_combined"]) ** 2 + (np.exp(b["combined"]) * b["se_combined"]) ** 2)
        pairs.append({"ev": ev, "ice": ice, "ev_pct": by[ev]["pct"], "ice_pct": by[ice]["pct"], "diff": r4(diff),
                      "ci": [r4(diff - 1.96 * se), r4(diff + 1.96 * se)]})
    pd_ = np.array([p["diff"] for p in pairs])
    return {"fits": rows, "contrast": {k: (r4(v) if isinstance(v, float) else v) for k, v in contrast.items()},
            "contrast_suv": {k: (r4(v) if isinstance(v, float) else v) for k, v in suv.items()},
            "pairs": pairs, "pairs_mean": r4(pd_.mean()),
            "toyota_honda": r4(f.loc[f["name"].str.match("Toyota|Honda"), "pct"].mean()),
            "other_ice": r4(f.loc[(f["fuel_group"] != "EV") & ~f["name"].str.match("Toyota|Honda"), "pct"].mean())}


def part_a() -> dict:
    raw = pd.read_parquet(LISTINGS, columns=COLS)
    listing_dates = [str(raw["first_seen_at"].min())[:10], str(raw["first_seen_at"].max())[:10]]
    d, log = DP.prepare(raw)
    del raw
    lo, hi = MAIN_AGES
    w = d[d["age"].between(lo, hi)]
    main = fits_block(w)
    sens = fits_block(d)
    profiles = {n: DP.adjusted_profile(g) for n, g in w.groupby("name")}
    ev_age = d.loc[d["fuel_group"] == "EV", "age"]
    return {"filters": log, "listing_dates": listing_dates, "miles_per_year": DP.MILES_PER_YEAR,
            "window": [lo, hi], "n_window": int(len(w)), "ev_share_window": r4((w["fuel_group"] == "EV").mean()),
            "ev_share_age_le5": r4((ev_age <= hi).mean()), "main": main, "sensitivity": sens, "profiles": profiles}


def part_b() -> dict:
    ref = pd.read_csv(ROOT / "data" / "nasa-rw" / "reference.csv", parse_dates=["date"])
    d = BT.normalise(ref)
    cells = BT.per_cell(d)
    hot, cold = (cells[cells["group"] == g] for g in ("40C", "ambiente"))
    t_hot = float(d.loc[d["group"] == "40C", "rw_temp_c"].median())
    t_cold = float(d.loc[d["group"] == "ambiente", "rw_temp_c"].median())
    curves = {c: {"ah": [r4(v) for v in g["throughput_ah"]], "soh": [r4(v) for v in g["soh"]],
                  "group": g["group"].iloc[0]} for c, g in d.groupby("cell")}
    rows = [{k: (r4(v) if isinstance(v, float) else v) for k, v in r.items()} for r in cells.to_dict("records")]
    return {"cells": rows, "curves": curves, "aborted": int(ref["capacity_ah"].isna().sum()),
            "checks": int(len(d)), "window_ah": BT.WINDOW_AH,
            "slope_hot": r4(hot["slope"].mean()), "slope_cold": r4(cold["slope"].mean()),
            "perm_slope": BT.permutation(hot["slope"].to_numpy(), cold["slope"].to_numpy()),
            "perm_30d": BT.permutation(hot["loss_per_30d"].to_numpy(), cold["loss_per_30d"].to_numpy()),
            "loss30_hot": r4(hot["loss_per_30d"].mean()), "loss30_cold": r4(cold["loss_per_30d"].mean()),
            "ah_day_hot": r4(hot["ah_per_day"].mean()), "ah_day_cold": r4(cold["ah_per_day"].mean()),
            "arrhenius": {k: ([r4(x) for x in v] if isinstance(v, list) else r4(v) if isinstance(v, float) else v)
                          for k, v in BT.arrhenius(hot["slope"].to_numpy(), cold["slope"].to_numpy(), t_hot, t_cold).items()},
            "ref_temp_hot": r4(hot["ref_temp"].mean()), "ref_temp_cold": r4(cold["ref_temp"].mean()),
            "efc_eol_cold": r4(cold["efc_eol"].mean())}


def main() -> None:
    import scipy
    data = {"p022": {"market": part_a(), "battery": part_b()},
            "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
