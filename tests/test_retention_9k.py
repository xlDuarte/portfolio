"""Phase 9k: B2B account retention — revenue bridge, return after silence and lapse risk (#095)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from customers import retention as R

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "retention-9k.json"
INVOICES = ROOT / "data" / "online-retail" / "invoices.csv.gz"


def toy():
    """Account 1 buys every 10 days; account 2 buys twice then stops; account 3 buys once."""
    rows = [(i, 1, d) for i, d in enumerate(range(0, 200, 10))]
    rows += [(100, 2, 0), (101, 2, 15), (200, 3, 5)]
    t0 = pd.Timestamp("2010-01-01")
    inv = pd.DataFrame([{"invoice": i, "customer": c, "timestamp": t0 + pd.Timedelta(days=d), "country": "United Kingdom",
                         "revenue": 100.0, "lines": 4, "units": 10} for i, c, d in rows])
    inv["date"] = inv["timestamp"].dt.normalize()
    return inv, t0


class Bridge(unittest.TestCase):
    def test_components_add_up(self):
        base = np.array([100.0, 50.0, 80.0, 20.0])
        nxt = np.array([0.0, 30.0, 120.0, 20.0])
        p = R.bridge_parts(base, nxt)
        self.assertAlmostEqual(p["churn"], 100 / 250)
        self.assertAlmostEqual(p["contraction"], 20 / 250)
        self.assertAlmostEqual(p["expansion"], 40 / 250)
        self.assertAlmostEqual(p["grr"], 1 - p["churn"] - p["contraction"])
        self.assertAlmostEqual(p["nrr"], p["grr"] + p["expansion"])
        self.assertAlmostEqual(p["logo_churn"], 0.25)

    def test_bootstrap_interval_contains_point(self):
        rng = np.random.default_rng(1)
        base = rng.gamma(2, 100, 500)
        nxt = np.where(rng.random(500) < 0.3, 0, base * rng.lognormal(0, 0.4, 500))
        b = R.bridge(base, nxt, n_boot=200, seed=0)
        for k in ("grr", "nrr", "logo_churn"):
            self.assertLessEqual(b["ci"][k][0], b[k])
            self.assertGreaterEqual(b["ci"][k][1], b[k])


class Silence(unittest.TestCase):
    def test_landmark_silence_and_return(self):
        inv, t0 = toy()
        L = R.landmarks(inv, [t0 + pd.Timedelta(days=50)], horizon_days=30).set_index("customer")
        self.assertEqual(set(L.index), {1, 2})              # account 3 has a single purchase day
        self.assertEqual(L.loc[1, "silence"], 10)            # last purchase on day 40
        self.assertEqual(L.loc[2, "silence"], 35)            # last purchase on day 15
        self.assertTrue(L.loc[1, "returned"])
        self.assertFalse(L.loc[2, "returned"])

    def test_cluster_rate_interval(self):
        rng = np.random.default_rng(2)
        df = pd.DataFrame({"customer": rng.integers(0, 300, 3000), "g": rng.integers(0, 2, 3000)})
        df["returned"] = rng.random(3000) < np.where(df["g"] == 0, 0.8, 0.3)
        t = R.cluster_rate(df, "g", n_boot=200)
        self.assertTrue(((t["lo"] <= t["mean"]) & (t["mean"] <= t["hi"])).all())
        self.assertAlmostEqual(t.loc[0, "mean"], 0.8, delta=0.03)


class Lapse(unittest.TestCase):
    def test_label_and_no_look_ahead(self):
        inv, t0 = toy()
        cut = t0 + pd.Timedelta(days=100)
        a = R.cohort(inv, cut, lookback_days=100, horizon_days=50)
        self.assertEqual(sorted(a.index), [1, 2])            # account 3 has one invoice in the window
        self.assertFalse(a.loc[1, "lapse"])
        self.assertTrue(a.loc[2, "lapse"])
        later = inv[inv["date"] < cut]                       # delete the future: features must not change
        b = R.cohort(later, cut, lookback_days=100, horizon_days=50)
        pd.testing.assert_frame_equal(a[R.FEATURES], b[R.FEATURES])
        self.assertTrue(b.loc[1, "lapse"])

    def test_mbg_zero_probability(self):
        params = (0.8, 10.0, 0.3, 5.0)
        x, t_x, T = np.array([0.0, 3.0, 3.0]), np.array([0.0, 20.0, 2.0]), np.array([20.0, 20.0, 20.0])
        self.assertTrue(np.allclose(R.mbg_p_zero(params, x, t_x, T, 0.0), 1.0))
        p10, p30 = R.mbg_p_zero(params, x, t_x, T, 10.0), R.mbg_p_zero(params, x, t_x, T, 30.0)
        self.assertTrue(((p30 <= p10) & (p10 <= 1) & (p30 >= 0)).all())
        self.assertGreater(p10[2], p10[1])                   # same purchases, longer silence: more likely gone
        no_drop = (0.8, 10.0, 1e-9, 1e9)                     # dropout switched off: pure Gamma–Poisson zero
        r, a = 0.8, 10.0
        np.testing.assert_allclose(R.mbg_p_zero(no_drop, x, t_x, T, 10.0), ((a + T) / (a + T + 10)) ** (r + x), rtol=1e-6)

    def test_lift_table(self):
        y = np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 1], bool)
        s = np.arange(10, 0, -1, dtype=float)
        v = np.array([10, 30, 1, 1, 1, 1, 1, 1, 1, 60], float)
        t = R.lift_table(y, s, v, shares=(0.2,))[0]
        self.assertAlmostEqual(t["lapses"], 2 / 3)
        self.assertAlmostEqual(t["revenue"], 40 / 100)


@unittest.skipUnless(SITE_JSON.exists() and INVOICES.exists(), "site JSON or invoices missing")
class Published(unittest.TestCase):
    def test_year_bridge_reproduces(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p095"]
        inv = R.load(INVOICES)
        A = R.window(inv, *d["settings"]["year_a"])
        B = R.window(inv, *d["settings"]["year_b"])["rev"].reindex(A.index).fillna(0)
        p = R.bridge_parts(A["rev"], B)
        self.assertEqual(p["accounts"], d["bridge"]["all"]["accounts"])
        self.assertAlmostEqual(p["nrr"], d["bridge"]["all"]["nrr"], places=6)
        self.assertAlmostEqual(p["grr"], d["bridge"]["all"]["grr"], places=6)

    def test_models_ranked_out_of_time(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p095"]["lapse"]
        auc = {m["model"]: m["auc"] for m in d["models"]}
        self.assertGreater(auc["logística: completo"], auc["logística: recência"])
        self.assertGreater(d["test"]["accounts"], 1000)
        self.assertAlmostEqual(d["train"]["lapse"], d["test"]["lapse"], delta=0.05)   # season-matched base rates


if __name__ == "__main__":
    unittest.main()
