"""Phase 9o: reference-class forecasting of construction cost growth (#021)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from capex import reference as C

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "capex-9o.json"


def toy():
    """Contract A: $200k in FY2017, +$20k after 6 months, +$30k after 3 years, +$50k after 5 years.
    Contract B: $100k (below the floor). Contract C: $300k repair, IDV-like row without award type is not passed in."""
    rows = [("A", "0", "2017-01-10", "2017", "Y1AA", 200_000), ("A", "1", "2017-07-10", "2017", "Y1AA", 20_000),
            ("A", "2", "2020-01-10", "2020", "Y1AA", 30_000), ("A", "3", "2022-03-10", "2022", "Y1AA", 50_000),
            ("B", "0", "2017-02-01", "2017", "Z2AA", 100_000), ("C", "0", "2019-05-01", "2019", "Z2AA", 300_000)]
    d = pd.DataFrame(rows, columns=["contract_award_unique_key", "modification_number", "action_date",
                                    "action_date_fiscal_year", "product_or_service_code", "base_and_all_options_value"])
    d["award_type"] = "DEFINITIVE CONTRACT"
    d["period_of_performance_start_date"] = d["action_date"]
    d["period_of_performance_current_end_date"] = "2023-01-01"
    return d


class Contracts(unittest.TestCase):
    def test_growth_at_horizons(self):
        z = C.contracts(toy())
        self.assertEqual(sorted(z.index), ["A", "C"])            # B below $150k
        self.assertAlmostEqual(z.loc["A", "g1"], 1.10)
        self.assertAlmostEqual(z.loc["A", "g4"], 1.25)            # the year-5 change is outside the horizon
        self.assertAlmostEqual(z.loc["C", "g4"], 1.0)
        self.assertEqual(z.loc["A", "group"], "Y")


class Quantiles(unittest.TestCase):
    def test_uplift_and_pinball(self):
        g = np.linspace(1.0, 2.0, 101)
        self.assertAlmostEqual(C.uplift(g, 0.8), 1.8)
        lo, hi = C.uplift_ci(g, 0.8, n_boot=300)
        self.assertLess(lo, 1.8)
        self.assertGreater(hi, 1.8)
        y = np.array([1.0, 2.0])
        self.assertAlmostEqual(C.pinball(y, 1.5, 0.8), (0.2 * 0.5 + 0.8 * 0.5) / 2)

    def test_portfolio_is_narrower_than_a_contract(self):
        pool = np.random.default_rng(0).lognormal(0, 0.2, 5000)
        r = C.portfolio_ratio(np.ones(400), np.zeros(400), {0: pool}, n_boot=500)
        self.assertLess(np.quantile(r, 0.8), np.quantile(pool, 0.8))
        self.assertAlmostEqual(np.mean(r), pool.mean(), delta=0.01)

    def test_size_class(self):
        self.assertEqual(list(C.size_class([1, 5, 10, 20], [5, 10, 15])), [0, 1, 2, 3])


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def test_coverage_and_shape(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p021"]
        for u in d["oot"]["uplifts"]:
            self.assertLessEqual(u["coverage_ci"][0], u["q"] + 0.03)
            self.assertGreaterEqual(u["coverage_ci"][1], u["q"] - 0.03)
        h = d["growth"]["hist"]
        self.assertEqual(sum(h["counts"]) + h["below"] + h["above"], d["rows"]["contracts"])
        self.assertEqual(d["oot"]["cal"]["n"] + d["oot"]["test"]["n"], d["rows"]["contracts"])


if __name__ == "__main__":
    unittest.main()
