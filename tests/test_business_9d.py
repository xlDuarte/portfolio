"""Phase 9d: diffusion curves (#011), digit tests and bunching (#038), monetary-unit sampling (#085)."""
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np

from adoption import audit as A
from adoption import diffusion as D

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "business-9d.json"


class Diffusion(unittest.TestCase):
    def test_logistic_recovered(self):
        t = np.arange(2010, 2024, dtype=float)
        s = D.f_logistic(t, 0.6, 2025.0)
        k, t0 = D.fit("logística (teto 100 %)", t, s)
        self.assertAlmostEqual(k, 0.6, places=6)
        self.assertAlmostEqual(t0, 2025.0, places=4)
        k, t0, m = D.fit("logística (teto livre)", t, D.f_logistic(t, 0.8, 2016.0, 0.9))
        self.assertAlmostEqual(m, 0.9, places=3)

    def test_bass_limits(self):
        self.assertAlmostEqual(float(D.f_bass(np.array([D.T0 + 1e-6]), 0.01, 0.4, 0.8)[0]), 0.0, places=5)
        self.assertAlmostEqual(float(D.f_bass(np.array([D.T0 + 200]), 0.01, 0.4, 0.8)[0]), 0.8, places=6)

    def test_drift_follows_recent_logit_trend(self):
        t = np.arange(2015, 2021, dtype=float)
        s = D.f_logistic(t, 0.5, 2024.0)
        f = D.forecast("deriva no logit", t, s, np.array([2021.0]))
        self.assertAlmostEqual(float(f[0]), float(D.f_logistic(2021.0, 0.5, 2024.0)), places=6)

    def test_bootstrap_band(self):
        rng = np.random.default_rng(0)
        t = np.arange(2010, 2024, dtype=float)
        s = D.f_logistic(t, 0.5, 2026.0) * np.exp(rng.normal(0, 0.1, len(t)))
        b = D.bootstrap("logística (teto 100 %)", t, s, np.array([2026.0, 2030.0]), n_boot=100)
        self.assertTrue(np.all(b["lo"] <= b["mid"]) and np.all(b["mid"] <= b["hi"]))


class Digits(unittest.TestCase):
    def test_expected_distributions(self):
        self.assertAlmostEqual(A.benford_first().sum(), 1.0)
        self.assertAlmostEqual(A.benford_two().sum(), 1.0)
        np.testing.assert_array_equal(A.leading(np.array([1234.5, 9.99, 0.0456 * 1000, 300.0]), 2), [12, 99, 45, 30])

    def test_benford_sample_conforms_and_uniform_does_not(self):
        rng = np.random.default_rng(1)
        x = np.exp(rng.uniform(np.log(10), np.log(1e6), 50000))     # log-uniform over 5 decades: exact Benford
        self.assertEqual(A.digit_test(x, 1)["verdict"], "conformidade próxima")
        u = rng.uniform(10, 1000, 50000)
        self.assertEqual(A.digit_test(u, 1)["verdict"], "não conformidade")

    def test_bunching_detects_excess(self):
        rng = np.random.default_rng(2)
        x = np.exp(rng.normal(5.5, 1.0, 40000))
        self.assertLess(abs(A.bunching(x, 300)["excess_ratio"]), 0.1)
        y = np.concatenate([x, rng.uniform(300, 320, 800)])
        self.assertAlmostEqual(A.bunching(y, 300)["excess"], 800, delta=200)   # the injected mass is recovered


class MUS(unittest.TestCase):
    def test_sample_size_and_zero_error_bound(self):
        n = A.mus_sample_size(1_000_000, 20_000)
        self.assertEqual(n, 150)                                   # 1e6 × 2.996 / 2e4
        self.assertAlmostEqual(A.stringer_uml(1_000_000, n, np.array([])), 1_000_000 * 2.9957 / 150, delta=1)
        self.assertGreater(A.stringer_uml(1_000_000, n, np.array([0.5])), A.stringer_uml(1_000_000, n, np.array([])))

    def test_pps_favours_large_items(self):
        rng = np.random.default_rng(3)
        bv = np.concatenate([np.full(990, 10.0), np.full(10, 10_000.0)])
        sel = A.mus_select(bv, 50, rng)
        self.assertTrue(set(range(990, 1000)).issubset(set(sel)))   # each large item exceeds the interval


class Data(unittest.TestCase):
    def test_iea_manifest(self):
        m = json.loads((ROOT / "data/iea-ev/manifest.json").read_text(encoding="utf-8"))
        b = (ROOT / "data/iea-ev/ev_sales_cars_historical.csv").read_bytes()
        self.assertEqual(hashlib.sha256(b).hexdigest(), m["files"]["ev_sales_cars_historical.csv"])
        self.assertEqual(hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest(), m["git_blob"])
        self.assertEqual(m["years"], [2010, 2023])


class Site(unittest.TestCase):
    def test_results(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))
        e = d["p011"]["mae"]
        self.assertLess(e["deriva no logit"]["1"], e["logística (teto 100 %)"]["1"])
        self.assertLess(e["logística (teto 100 %)"]["3"], e["último valor"]["3"])
        b = d["p038"]["bunching"]
        self.assertGreater(b["uk"]["ratio"], 0.5)
        self.assertLess(abs(b["non_uk"]["ratio"]), 0.2)
        self.assertLess(b["placebo_max"], 0.2)
        k = list(d["p085"]["designs"].values())[0]
        self.assertLess(1 - k["results"]["concentrado"]["0.03"]["mus_reject"], 0.05)
        self.assertGreater(1 - k["results"]["concentrado"]["0.03"]["srs_reject"], 0.3)


if __name__ == "__main__":
    unittest.main()
