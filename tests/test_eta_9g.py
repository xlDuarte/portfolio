"""Phase 9g: delivery promises and conformal bounds (#030).

Analytical checks run everywhere. Checks on the Olist orders skip when the CSVs are not in data/external/hf/olist/
(they are not versioned: `python scripts/fetch_hf.py fetch olist`)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from eta import conformal as C
from eta import orders as O

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "eta-9g.json"
HAS_OLIST = (O.RAW / "olist_orders_dataset.csv").exists()


class Conformal(unittest.TestCase):
    def test_quantile_index(self):
        s = np.arange(1, 20, dtype=float)                       # n = 19: ⌈20·0.95⌉ = 19 → the largest
        self.assertEqual(C.conformal_quantile(s, 0.05), 19.0)
        self.assertEqual(C.conformal_quantile(s, 0.5), 10.0)
        self.assertEqual(C.conformal_quantile(np.arange(5.0), 0.05), np.inf)

    def test_split_coverage_exchangeable(self):
        rng = np.random.default_rng(0)
        cov = []
        for _ in range(200):
            y = rng.gamma(2.0, 3.0, 400)
            base = np.full(400, 5.0)
            b = C.split_bound(base[200:], y[:200] - base[:200], 0.1)
            cov.append(C.coverage(y[200:], b))
        self.assertGreaterEqual(np.mean(cov), 0.9)              # marginal guarantee
        self.assertLess(np.mean(cov), 0.92)                      # and not much above (1 − α + 1/(n+1))

    def test_mondrian_groupwise(self):
        rng = np.random.default_rng(1)
        g = np.repeat(["a", "b"], 2000)
        y = np.where(g == "a", rng.exponential(1, 4000), rng.exponential(5, 4000))
        base = np.zeros(4000)
        cal, te = np.arange(4000) % 2 == 0, np.arange(4000) % 2 == 1
        b = C.mondrian_bound(base[te], g[te], y[cal], g[cal], 0.1)
        for k in ("a", "b"):
            self.assertAlmostEqual(C.coverage(y[te][g[te] == k], b[g[te] == k]), 0.9, delta=0.03)

    def test_stream_uses_only_delivered_labels(self):
        # three orders, all bought before any delivery: no update can happen, all get the history quantile
        purchase = np.array([0.0, 1.0, 2.0])
        delivered = np.array([10.0, 11.0, 12.0])
        base = np.zeros(3)
        y = np.array([100.0, 100.0, 100.0])
        hist = [(-1.0, float(s)) for s in range(1, 40)]
        r = C.aci_stream(purchase, delivered, base, y, hist, 0.1, 0.5, 100)
        self.assertTrue(np.all(r["bound"] == r["bound"][0]))
        self.assertTrue(np.all(r["alpha_t"] == 0.1))
        # a fourth order bought after the first delivery sees one miss: α drops by γ(1 − α)
        r = C.aci_stream(np.r_[purchase, 10.5], np.r_[delivered, 20.0], np.zeros(4), np.r_[y, 1.0], hist, 0.1, 0.5, 100)
        self.assertAlmostEqual(r["alpha_t"][3], 0.1 + 0.5 * (0.1 - 1))

    def test_frontier(self):
        y = np.arange(100, dtype=float)
        k, mean = C.promise_for_rate(y, np.zeros(100), 0.9)
        self.assertAlmostEqual(np.mean(y <= k), 0.91, delta=0.011)
        self.assertAlmostEqual(mean, k)
        g = C.frontier_gap(y, y * 0, y, 0.9, np.arange(100) // 10, B=50)
        self.assertLess(g["gap"], 0)                              # a perfect predictor needs a shorter promise


class SellerHistory(unittest.TestCase):
    def test_no_future_leak(self):
        t = pd.Timestamp("2018-01-01")
        d = pd.DataFrame({"seller_id": ["s"] * 3,
                          "order_purchase_timestamp": [t, t + pd.Timedelta(days=1), t + pd.Timedelta(days=20)],
                          "order_delivered_customer_date": [t + pd.Timedelta(days=10), t + pd.Timedelta(days=5),
                                                            t + pd.Timedelta(days=30)],
                          "lead": [10.0, 4.0, 10.0]})
        h = O.add_seller_history(d, prior_mean=0.0)
        self.assertEqual(h["seller_n"].tolist(), [0, 0, 2])        # order 2 bought before order 1 was delivered
        self.assertAlmostEqual(h["seller_ll"].iloc[2], (np.log1p(10) + np.log1p(4)) / (2 + O.SHRINK))


@unittest.skipUnless(HAS_OLIST, "Olist CSVs not fetched")
class OlistData(unittest.TestCase):
    def test_counts(self):
        d, log = O.load()
        self.assertEqual(log["orders"], 99441)
        self.assertEqual(log["single_seller"], 95195)
        self.assertTrue((d["lead"] > 0).all())


class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p030"]

    def test_numbers(self):
        d = self.d
        self.assertEqual(sum(d["n"].values()), 42948 + 13472 + 38511)
        for g in d["gaps"].values():
            self.assertLess(g["ci"][1], 0)
        M = {m["key"]: m for m in d["methods"]}
        self.assertAlmostEqual(M["rolling"]["coverage"], 0.95, delta=0.01)
        self.assertGreater(M["split"]["mean_bound"], M["rolling"]["mean_bound"])
        self.assertLess(d["open_share_test"], 0.02)
        self.assertEqual(len(d["weekly"]["weeks"]), len(d["weekly"]["rolling"]))


if __name__ == "__main__":
    unittest.main()
