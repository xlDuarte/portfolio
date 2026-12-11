"""Phase 9i: seller churn with survival analysis (#031). Checks on the Olist files skip when they are not fetched."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from churn import sellers as SL
from churn import survival as SV

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "churn-9i.json"
HAS_OLIST = (SL.RAW / "olist_order_reviews_dataset.csv").exists()


class Survival(unittest.TestCase):
    def test_kaplan_meier_textbook(self):
        T = np.array([1, 2, 2, 3, 4, 5.0])
        E = np.array([1, 1, 0, 1, 0, 1], bool)
        times, S, se = SV.kaplan_meier(T, E)
        self.assertEqual(times.tolist(), [1, 2, 3, 5])
        np.testing.assert_allclose(S, [5 / 6, 5 / 6 * 4 / 5, 5 / 6 * 4 / 5 * 2 / 3, 0.0])
        self.assertEqual(float(SV.step(times, S, 0.5)[0]), 1.0)

    def test_concordance(self):
        T = np.array([1, 2, 3, 4.0])
        E = np.ones(4, bool)
        self.assertEqual(SV.concordance(T, E, -T), 1.0)          # higher risk fails first
        self.assertEqual(SV.concordance(T, E, T), 0.0)

    def test_no_censoring_reduces_to_plain_metrics(self):
        rng = np.random.default_rng(0)
        T = rng.exponential(100, 500)
        E = np.ones(500, bool)
        risk = -T + rng.normal(0, 40, 500)
        p = 1 / (1 + np.exp(-(risk - risk.mean()) / risk.std()))
        y = (T <= 80).astype(float)
        G = (np.array([1e9]), np.array([1.0]))                    # no censoring: G ≡ 1
        self.assertAlmostEqual(SV.ipcw_brier(T, E, p, 80, G), np.mean((p - y) ** 2), places=10)
        self.assertAlmostEqual(SV.td_auc(T, E, risk, 80, G), roc_auc_score(y, risk), places=10)

    def test_calibration_deciles_cover(self):
        rng = np.random.default_rng(1)
        p = rng.uniform(0.1, 0.6, 3000)
        T = np.where(rng.uniform(size=3000) < p, rng.uniform(0, 180, 3000), 400.0)
        E = T < 400
        out = SV.calibration_deciles(T, E, p, 180)
        self.assertEqual(sum(b["n"] for b in out), 3000)
        self.assertTrue(all(b["lo"] - 0.02 <= b["pred"] <= b["hi"] + 0.02 for b in out))


class Lifetimes(unittest.TestCase):
    def tables(self):
        t0 = pd.Timestamp("2017-01-01")
        orders = pd.DataFrame({
            "order_id": list("abcdef"), "customer_id": list("uvwxyz"),
            "order_status": ["delivered"] * 5 + ["canceled"],
            "order_purchase_timestamp": [t0, t0 + pd.Timedelta(days=50), t0 + pd.Timedelta(days=200),   # seller s1
                                         t0, SL.END - pd.Timedelta(days=10),                             # seller s2
                                         t0 + pd.Timedelta(days=300)],                                   # cancelled
            "order_delivered_customer_date": [t0 + pd.Timedelta(days=5), t0 + pd.Timedelta(days=95),
                                              t0 + pd.Timedelta(days=205), t0 + pd.Timedelta(days=5), pd.NaT, pd.NaT],
            "order_estimated_delivery_date": [t0 + pd.Timedelta(days=10)] * 6})
        items = pd.DataFrame({"order_id": list("abcdef"), "order_item_id": 1, "product_id": "p",
                              "seller_id": ["s1", "s1", "s1", "s2", "s2", "s1"], "price": 10.0, "freight_value": 1.0})
        reviews = pd.DataFrame({"order_id": ["a", "b"], "review_score": [5, 1],
                                "review_creation_date": [t0 + pd.Timedelta(days=6), t0 + pd.Timedelta(days=96)]})
        sellers = pd.DataFrame({"seller_id": ["s1", "s2"], "seller_state": ["SP", "RS"]})
        products = pd.DataFrame({"product_id": ["p"], "product_category_name": ["x"]})
        return {"orders": orders, "items": items, "reviews": reviews, "sellers": sellers, "products": products}

    def test_events_censoring_and_landmark(self):
        t = self.tables()
        g, lines, log = SL.lifetimes(t)
        self.assertTrue(g.loc["s1", "event"])
        self.assertAlmostEqual(g.loc["s1", "T"], 200 + SL.INACTIVE)          # cancelled order ignored
        self.assertFalse(g.loc["s2", "event"])                               # sold 10 days before the end
        d = SL.landmark_features(g, lines, t)
        self.assertEqual(d.loc["s1", "orders"], 2)                           # day-200 sale is after the landmark
        self.assertEqual(d.loc["s1", "reviews"], 1)                          # the day-96 review is after day 90
        self.assertAlmostEqual(d.loc["s1", "recency"], 40.0)


@unittest.skipUnless(HAS_OLIST, "Olist CSVs not fetched")
class OlistData(unittest.TestCase):
    def test_counts(self):
        t = SL.load()
        g, _, log = SL.lifetimes(t)
        self.assertEqual(log["sellers"], 3053)
        self.assertEqual(log["churn_observed"], 1256)


class Published(unittest.TestCase):
    def test_numbers(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p031"]
        self.assertEqual(d["n_train"] + d["n_test"], d["n_landmark"])
        self.assertIn(d["cut"], (30, 60, 90))
        self.assertEqual(d["cut"], int(max((k for k in d["llf"] if k.isdigit()), key=lambda k: d["llf"][k])))
        m = {r["model"]: r for r in d["discrimination"]}
        self.assertGreater(m["Cox com efeito da recência dividido no tempo"]["c"], m["Cox de riscos proporcionais"]["c"])
        cal = d["calibration"]
        self.assertLess(cal["base recalibrada nas coortes mais recentes do treino"]["brier"], cal["só a taxa do treino, sem modelo"]["brier"])


if __name__ == "__main__":
    unittest.main()
