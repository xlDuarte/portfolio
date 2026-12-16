"""Phase 9l: spend analytics on Interior contract obligations (#089)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from spend import analytics as S

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "spend-9l.json"
MANIFEST = ROOT / "data" / "hf" / "usaspending-interior.json"


class Concentration(unittest.TestCase):
    def test_gini_and_hhi_extremes(self):
        self.assertAlmostEqual(S.gini(np.ones(50)), 0.0)
        x = np.zeros(100); x[0] = 1
        self.assertAlmostEqual(S.gini(x), 0.99)
        self.assertAlmostEqual(S.hhi([1, 1, 1, 1]), 2500)
        self.assertAlmostEqual(S.hhi([5]), 10_000)

    def test_concentration_counts(self):
        a = pd.Series([50.0, 30.0, 10.0, 5.0, 5.0, -3.0])
        c = S.concentration(a)
        self.assertEqual(c["suppliers"], 5)                  # negative net dropped
        self.assertAlmostEqual(c["top10"], 1.0)
        self.assertEqual(c["for80"], 2)                      # 50 + 30 = 80 %
        self.assertAlmostEqual(c["lorenz"]["y"][-1], 1.0)
        self.assertAlmostEqual(c["lorenz"]["y"][0], 0.0)


class Bunching(unittest.TestCase):
    def smooth(self, n, seed):
        rng = np.random.default_rng(seed)
        return rng.lognormal(np.log(150_000), 0.6, n)

    def test_no_bunching_on_smooth_density(self):
        r = S.bunching_ci(self.smooth(60_000, 1), 250_000, n_boot=100, seed=0, round_steps=())
        self.assertLess(r["ci"]["B"][0], 0)
        self.assertGreater(r["ci"]["B"][1], 0)

    def test_recovers_shifted_mass(self):
        v = self.smooth(60_000, 2)
        move = (v > 250_000) & (v <= 275_000)
        rng = np.random.default_rng(3)
        pick = move & (rng.random(len(v)) < 0.4)
        v[pick] = rng.uniform(240_001, 250_000, pick.sum())          # 40 % of awards just above move just below
        r = S.bunching(v, 250_000, round_steps=(), above=25_000)
        self.assertAlmostEqual(r["B"], pick.sum(), delta=0.25 * pick.sum())

    def test_threshold_value_counts_below(self):
        r = S.bunching(np.array([250_000.0] * 10 + [100_000.0]), 250_000, round_steps=())
        i = r["edges"].index(250_000)
        self.assertEqual(r["counts"][i], 10)


class YearEnd(unittest.TestCase):
    def test_weeks_and_ratio(self):
        self.assertEqual(list(S.weeks_from_end([0, 6, 7, 363, 364, 365])), [0, 0, 1, 51, 51, 51])
        days_left = np.arange(365)
        amount = np.where(days_left < 7, 5.0, 1.0)
        self.assertAlmostEqual(S.last_week_ratio(amount, days_left, 365), 5.0)

    def test_prepare_flags(self):
        df = pd.DataFrame({c: [None, None] for c in S.COLUMNS})
        df["award_type"] = ["PURCHASE ORDER", None]
        df["action_date"] = ["2024-09-28", "2024-09-28"]
        df["action_date_fiscal_year"] = ["2024", "2024"]
        df["product_or_service_code"] = ["R499", "7030"]
        df["recipient_uei"] = ["U1", "U2"]
        df["funding_agency_code"] = ["014", "075"]
        d = S.prepare(df)
        self.assertEqual(len(d), 1)                          # IDV row dropped
        self.assertEqual(int(d["days_left"].iloc[0]), 2)
        self.assertEqual(d["category"].iloc[0], "Serviços profissionais e administrativos")
        self.assertTrue(d["own_funds"].iloc[0])


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def test_manifest_pinned(self):
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertRegex(m["revision"], r"^[0-9a-f]{40}$")
        self.assertEqual(m["n_files"], 11)

    def test_threshold_moved(self):
        e = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p089"]["threshold"]["estimates"]
        self.assertGreater(e["after_250000"]["ci"]["B"][0], 0)
        self.assertGreater(e["before_150000"]["ci"]["B"][0], 0)
        self.assertGreater(e["after_250000"]["b"], e["before_250000"]["b"])
        self.assertLess(e["after_150000"]["b"], e["before_150000"]["b"])

    def test_year_end_shape(self):
        y = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p089"]["year_end"]
        self.assertEqual(len(y["weeks"]), 52)
        self.assertAlmostEqual(sum(w["mean"] for w in y["weeks"]), 1.0, places=2)


if __name__ == "__main__":
    unittest.main()
