"""Phase 9e: fleet residual value (#022) — used-car depreciation and battery capacity fade."""
import hashlib
import json
import unittest
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd

from fleet import battery as BT
from fleet import depreciation as DP

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "fleet-9e.json"
NASA = ROOT / "data" / "nasa-rw"


def toy_listings(n=600, seed=0):
    rng = np.random.default_rng(seed)
    age = rng.integers(0, 6, n).astype(float)
    miles = np.clip(age * 12_000 + rng.normal(0, 6_000, n), 500, None)
    trim = rng.choice(["base", "top"], n)
    logp = 10.4 - 0.08 * age - 0.04 * miles / 1e4 + 0.2 * (trim == "top") + rng.normal(0, 0.05, n)
    return pd.DataFrame({"make": "Toyota", "model": "RAV4", "trim": trim, "year": DP.LISTING_YEAR - age,
                         "price_usd": np.exp(logp), "mileage_miles": miles, "fuel": "Gasoline", "stock_type": "Used",
                         "vin": [f"V{i}" for i in range(n)], "first_seen_at": "2026-10-17"})


class Depreciation(unittest.TestCase):
    def test_slopes_recovered(self):
        d, _ = DP.prepare(toy_listings())
        f = DP.fit_model(d)
        self.assertAlmostEqual(f["b_age"], -0.08, delta=0.01)
        self.assertAlmostEqual(f["c_miles"], -0.04, delta=0.01)
        self.assertAlmostEqual(f["combined"], f["b_age"] + 1.2 * f["c_miles"], places=10)
        self.assertLess(f["se_combined"], f["se_age"])          # the combination is better identified

    def test_prepare_filters(self):
        raw = toy_listings(50)
        raw.loc[0, "vin"] = raw.loc[1, "vin"]                   # duplicate VIN
        raw.loc[2, "fuel"] = "Hybrid"                           # wrong powertrain for the comparator
        raw.loc[3, "stock_type"] = "New"
        raw.loc[4, "price_usd"] = 500                           # implausible price
        raw.loc[5, ["make", "model"]] = ["HYUNDAI", "TUCSON"]   # upper-case spelling still matches
        d, log = DP.prepare(raw)
        self.assertEqual(log["used"], 49)
        self.assertEqual(log["dropped_price"], 1)
        self.assertEqual(len(d), 49 - 1 - 1 - 1)
        self.assertIn("Hyundai Tucson", set(d["name"]))

    def test_pct_and_profile(self):
        self.assertAlmostEqual(DP.pct(np.log(0.9)), 10.0, places=10)
        d, _ = DP.prepare(toy_listings(3000, 1))
        p = DP.adjusted_profile(d)
        rel5 = p["rel"][p["ages"].index(5.0)]
        self.assertAlmostEqual(rel5, np.exp(4 * (-0.08 - 0.048)), delta=0.02)

    def test_contrast_permutation_count(self):
        f = pd.DataFrame({"fuel_group": ["EV"] * 5 + ["combustão"] * 9, "pct": np.r_[np.full(5, 11.0), np.full(9, 7.0)]
                          + np.linspace(-0.1, 0.1, 14)})
        c = DP.group_contrast(f, "pct")
        self.assertEqual(c["n_perm"], comb(14, 5))
        self.assertAlmostEqual(c["p_perm"], 1 / comb(14, 5), delta=1e-12)   # only the observed split is as extreme
        self.assertGreater(c["diff"], 3.5)


class Battery(unittest.TestCase):
    def test_manifest_and_table(self):
        m = json.loads((NASA / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256((NASA / "reference.csv").read_bytes()).hexdigest(), m["derived"]["reference.csv"])
        self.assertEqual(m["license"], "CC BY 4.0")
        ref = pd.read_csv(NASA / "reference.csv")
        self.assertEqual(ref["cell"].nunique(), 8)
        self.assertEqual(len(ref), 164)
        self.assertEqual(int(ref["capacity_ah"].isna().sum()), m["aborted_reference_discharges"])
        first = ref.groupby("cell")["capacity_ah"].first()
        self.assertTrue(first.between(2.0, 2.2).all())          # 18650 cells rated ~2.1 Ah
        self.assertTrue((ref.groupby("cell")["throughput_ah"].apply(lambda s: s.is_monotonic_increasing)).all())

    def test_slope_and_eol(self):
        ah = np.arange(0, 600, 50.0)
        g = pd.DataFrame({"throughput_ah": ah, "soh": 1 - 0.0004 * ah})
        self.assertAlmostEqual(BT.fade_slope(g), 4.0, places=10)
        self.assertAlmostEqual(BT.ah_to_eol(g), 500.0, places=8)
        self.assertIsNone(BT.ah_to_eol(g[g["throughput_ah"] < 400]))

    def test_arrhenius_and_permutation(self):
        x = np.array([4.0, 4.1, 4.2, 4.3])
        a = BT.arrhenius(x, x, 47.4, 23.6, B=2000)
        self.assertAlmostEqual(a["ratio"], 1.0)
        self.assertAlmostEqual(a["ea_kj"], 0.0, places=10)
        self.assertAlmostEqual(a["rule_ratio"], 2 ** 2.38, places=10)
        p = BT.permutation(x + 10, x)
        self.assertEqual(p["n"], 70)
        self.assertAlmostEqual(p["p"], 2 / 70)


class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p022"]

    def test_market_numbers(self):
        m = self.d["market"]
        self.assertEqual(m["filters"]["listings"], 1_614_161)
        self.assertEqual(len(m["main"]["fits"]), 14)
        c = m["main"]["contrast"]
        self.assertAlmostEqual(c["diff"], c["ev_mean"] - c["ice_mean"], places=3)
        self.assertLess(c["ci"][0], c["diff"])
        for f in m["main"]["fits"]:
            self.assertLess(f["ci"][0], f["pct"])
            self.assertGreater(f["ci"][1], f["pct"])
            self.assertGreater(f["n"], 500)

    def test_battery_numbers(self):
        b = self.d["battery"]
        self.assertEqual(b["perm_slope"]["n"], 70)
        self.assertEqual(len(b["cells"]), 8)
        lo, hi = b["arrhenius"]["ratio_ci"]
        self.assertLess(lo, b["arrhenius"]["ratio"])
        self.assertLess(hi, b["arrhenius"]["rule_ratio"])

    def test_listings_not_redistributed(self):
        man = json.loads((ROOT / "data" / "hf" / "usa-used-cars.json").read_text(encoding="utf-8"))
        self.assertFalse(man["redistribute"])
        self.assertFalse((ROOT / "data" / "usa-used-cars").exists())


if __name__ == "__main__":
    unittest.main()
