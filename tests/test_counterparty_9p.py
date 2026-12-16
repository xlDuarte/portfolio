"""Phase 9p: supplier default risk at award (#033)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from counterparty import default as D

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "counterparty-9p.json"


def toy():
    """V1 wins A (2018-01-01), is terminated on A (2019-01-01, and again 2019-09-01), wins B (2019-06-01) and C
    (2021-06-01, 731 days after B). V2 wins D below the floor and E, terminated after the 3-year horizon.
    The later termination of A is listed first, so the look-back must use the earliest termination date."""
    rows = [("A", "2", "2019-09-01", "E", "V1", 0), ("A", "0", "2018-01-01", "C", "V1", 100_000),
            ("A", "1", "2019-01-01", "E", "V1", 0), ("B", "0", "2019-06-01", "C", "V1", 50_000),
            ("C", "0", "2021-06-01", "C", "V1", 30_000), ("D", "0", "2018-03-01", "C", "V2", 10_000),
            ("E", "0", "2018-06-01", "C", "V2", 40_000), ("E", "1", "2022-01-01", "X", "V2", 0)]
    d = pd.DataFrame(rows, columns=["contract_award_unique_key", "modification_number", "action_date",
                                    "action_type_code", "recipient_uei", "base_and_all_options_value"])
    d["action_date_fiscal_year"] = pd.to_datetime(d["action_date"]).dt.year
    return d


class Awards(unittest.TestCase):
    def setUp(self):
        self.a = D.awards(toy()).set_index("contract_award_unique_key").sort_index()

    def test_floor_and_outcome(self):
        self.assertEqual(sorted(self.a.index), ["A", "B", "C", "E"])          # D below $25k
        self.assertTrue(self.a.loc["A", "event"])
        self.assertFalse(self.a.loc["E", "event"])                           # terminated after 3 years
        self.assertFalse(self.a.loc["B", "event"])

    def test_lookback_counts(self):
        a = self.a
        self.assertEqual((a.loc["A", "prior_awards"], a.loc["A", "prior_terminations"]), (0, 0))
        self.assertEqual((a.loc["B", "prior_awards"], a.loc["B", "prior_terminations"]), (1, 1))
        self.assertEqual((a.loc["C", "prior_awards"], a.loc["C", "prior_terminations"]), (0, 0))  # 731 days
        self.assertEqual(a.loc["E", "prior_awards"], 0)                      # D is below the floor

    def test_features(self):
        a = self.a.assign(number_of_offers_received=["1", "3", "8", None], extent_competed_code=["A", "A", "D", "C"],
                          product_or_service_code=["S201", "Y1AA", "7030", "R499"],
                          contracting_officers_determination_of_business_size_code=["S", "O", "S", "O"],
                          type_of_set_aside_code=["NONE", "SBA", None, "NONE"], type_of_contract_pricing_code="J",
                          commercial_item_acquisition_procedures_code="D", award_type="PURCHASE ORDER",
                          awarding_agency_code=["012", "014", "036", "075"])
        X = D.features(a)
        self.assertEqual(list(X["new_vendor"]), [1.0, 0.0, 1.0, 1.0])
        self.assertEqual(list(X["offers_2_5"]), [0.0, 1.0, 0.0, 0.0])
        self.assertEqual(list(X["offers_6plus"]), [0.0, 0.0, 1.0, 0.0])
        self.assertEqual(list(X["not_competed"]), [0.0, 0.0, 0.0, 1.0])
        self.assertEqual(list(X["set_aside"]), [0.0, 1.0, 0.0, 0.0])
        self.assertEqual(list(X["utilities_housekeeping"]), [1.0, 0.0, 0.0, 0.0])
        self.assertEqual(list(X["product"]), [0.0, 0.0, 1.0, 0.0])
        self.assertEqual(list(X["agency_hhs"]), [0.0, 0.0, 0.0, 1.0])
        self.assertAlmostEqual(X["log_value"].iloc[0], 5.0)


class Ranking(unittest.TestCase):
    def test_average_precision(self):
        self.assertAlmostEqual(D.average_precision([1, 0, 1, 0], [0.9, 0.8, 0.7, 0.1]), (1 + 2 / 3) / 2)
        self.assertAlmostEqual(D.average_precision([1, 1, 0], [3, 2, 1]), 1.0)

    def test_capture(self):
        y = np.zeros(10, bool)
        y[[0, 9]] = True
        cap, lift = D.capture_at(y, -np.arange(10.0), 0.1)
        self.assertAlmostEqual(cap, 0.5)
        self.assertAlmostEqual(lift, 5.0)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p033"]

    def test_counts(self):
        r = self.d["rows"]
        self.assertEqual(r["train"] + r["test"], r["awards"])
        self.assertEqual(r["events_train"] + r["events_test"], r["events"])
        self.assertEqual(sum(r["agencies"].values()), r["awards"])
        self.assertLessEqual(r["fixed_price_events"], r["events"])
        self.assertAlmostEqual(r["rate"], r["events"] / r["awards"], places=5)
        self.assertEqual(sum(x["events"] for x in self.d["deciles"]), r["events_test"])
        self.assertEqual(self.d["profile"][0]["n"], r["awards"])

    def test_intervals_and_monotone_capture(self):
        for c in self.d["coefficients"]:
            self.assertLessEqual(c["lo"], c["or"])
            self.assertLessEqual(c["or"], c["hi"])
        for m in self.d["models"]:
            self.assertLessEqual(m["auc_ci"][0], m["auc"])
            self.assertLessEqual(m["auc"], m["auc_ci"][1])
            caps = [m["capture"][k]["share"] for k in ("0.01", "0.05", "0.1")]
            self.assertEqual(caps, sorted(caps))
        logit = self.d["models"][0]
        self.assertGreater(logit["auc"], 0.8)
        self.assertLess(logit["capture"]["0.01"]["precision"], 0.05)          # a monitoring score, not a verdict


if __name__ == "__main__":
    unittest.main()
