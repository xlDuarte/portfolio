"""Phase 9h: reconciliation of credit notes and refund provision (#088)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from refunds import matching as MT
from refunds import provision as PV

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "refunds-9h.json"


def toy():
    t = pd.Timestamp("2011-01-01")
    rows = [  # invoice, code, customer, time, qty, price
        ("1", "A", 1, t, 10, 2.0), ("2", "A", 1, t + pd.Timedelta(days=10), 5, 2.0),
        ("C1", "A", 1, t + pd.Timedelta(days=12), -7, 2.0),          # lifo: 5 from invoice 2, 2 from invoice 1
        ("C2", "X", 1, t + pd.Timedelta(days=1), -1, 3.0),           # no earlier sale of X
        ("3", "X", 1, t + pd.Timedelta(days=2), 1, 3.0),             # sold after the credit: must not match
        ("C3", "M", 2, t, -1, 9.0),                                   # manual adjustment, not a product
    ]
    return pd.DataFrame(rows, columns=["Invoice", "StockCode", "Customer ID", "InvoiceDate", "Quantity", "Price"]).assign(
        Description="x", Country="UK")


class Matching(unittest.TestCase):
    def test_lifo_and_fifo(self):
        sales, canc, log = MT.prepare(toy())
        self.assertEqual(log["cancel_nonproduct_lines"], 1)
        m, u = MT.match(sales, canc, "lifo")
        a = m.groupby("sale")["qty"].sum()
        inv = sales.loc[a.index, "Invoice"].tolist()
        self.assertEqual(dict(zip(inv, a.tolist())), {"1": 2, "2": 5})
        self.assertEqual(u["reason"].tolist(), ["sem venda anterior"])
        mf, _ = MT.match(sales, canc, "fifo")
        self.assertEqual(mf["qty"].tolist(), [7])
        self.assertTrue((m["lag_days"] >= 0).all())


class Provision(unittest.TestCase):
    def setUp(self):
        # 8 cohorts with sales 100 and a fixed refund pattern 3, 2, 1 at lags 0, 1, 2
        self.n = 8
        self.S = np.full(self.n, 100.0)
        self.R = np.zeros((self.n, self.n))
        for i in range(self.n):
            for k, v in enumerate([3.0, 2.0, 1.0]):
                if i + k < self.n:
                    self.R[i, k] = v

    def test_target_and_exact_methods(self):
        t = 4
        self.assertEqual(PV.target(self.R, t, 2), 2 + 1 + 1)        # cohort 4: lags 1, 2; cohort 3: lag 2
        self.assertAlmostEqual(PV.rate_by_lag(self.S, self.R, t, 2), 4.0)
        self.assertAlmostEqual(PV.chain_ladder(self.S, self.R, t, 2), 4.0)

    def test_observed_mask_has_no_future(self):
        m = PV.observed_mask(self.n, 3)
        i, k = np.nonzero(m)
        self.assertTrue(np.all(i + k <= 3))

    def test_triangle_and_customer_arrays(self):
        p = pd.Period
        sales = pd.DataFrame({"sale_month": [p("2011-01", "M"), p("2011-02", "M")], "value": [100.0, 50.0],
                              "customer": [1, 2]})
        ref = pd.DataFrame({"sale_month": [p("2011-01", "M")], "credit_month": [p("2011-02", "M")], "value": [5.0],
                            "customer": [1]})
        months, S, R = PV.triangle(sales, ref)
        self.assertEqual(S.tolist(), [100.0, 50.0])
        self.assertEqual(R[0, 1], 5.0)
        Sc, Rc = PV.customer_arrays(sales, ref, months)
        self.assertTrue(np.allclose(Sc.sum(0), S) and np.allclose(Rc.sum(0), R))


class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p088"]

    def test_numbers(self):
        d = self.d
        self.assertEqual(d["lines"]["lines"], 1067371)
        self.assertEqual(d["lines"]["cancel_lines"], 18390)
        self.assertGreater(d["matched_value"] / d["credit_value"], 0.9)
        self.assertEqual(len(d["corrections"]), 2)
        self.assertLess(d["summary"]["rate"]["mae"], d["summary"]["zero"]["mae"])
        self.assertEqual(len(d["backtest"]), 13)
        for r in d["backtest"]:
            if r["past_cutoffs"]:
                self.assertLess(r["lo"], r["hi"])
            else:
                self.assertIsNone(r["lo"])


if __name__ == "__main__":
    unittest.main()
