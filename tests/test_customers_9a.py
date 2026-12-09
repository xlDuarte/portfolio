"""Phase 9a: BG/NBD, MBG/NBD and gamma-gamma (#039, #081) and RFM segmentation (#084)."""
import gzip
import hashlib
import json
import re
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from customers import clv as C
from customers import segments as SG

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "customers-9a.json"
P = (0.8, 8.0, 0.6, 3.0)


class Formulas(unittest.TestCase):
    """Closed forms against simulation of the generative story."""

    def test_unconditional_expectations(self):
        rng = np.random.default_rng(0)
        for model, f in (("bg", C.bgnbd_expected), ("mbg", C.mbgnbd_expected)):
            x, _, _ = C.simulate(P, 20000, 30.0, model, rng)
            se = x.std() / np.sqrt(len(x))
            self.assertLess(abs(x.mean() - f(P, 30.0)), 4 * se, model)

    def test_conditional_expectations(self):
        rng = np.random.default_rng(1)
        for model, f in (("bg", C.bgnbd_conditional), ("mbg", C.mbgnbd_conditional)):
            x, tx, fut = C.simulate(P, 20000, 20.0, model, rng, horizon=10.0)
            e = f(P, x, tx, np.full(len(x), 20.0), 10.0)
            self.assertAlmostEqual(fut.mean(), e.mean(), delta=0.03, msg=model)

    def test_fit_recovers_rate_parameters(self):
        rng = np.random.default_rng(2)
        x, tx, _ = C.simulate(P, 8000, 40.0, "mbg", rng)
        r, alpha, a, b = C.fit("mbg", x, tx, np.full(len(x), 40.0))
        self.assertAlmostEqual(r / alpha, P[0] / P[1], delta=0.01)
        self.assertAlmostEqual(a / (a + b), P[2] / (P[2] + P[3]), delta=0.04)

    def test_count_pmf_sums_to_one(self):
        self.assertAlmostEqual(C.bgnbd_count_pmf(P, 30.0, 200).sum(), 1.0, places=6)

    def test_p_alive_artefact(self):
        self.assertEqual(float(C.p_alive(P, 0, 0.0, 30.0)), 1.0)
        self.assertLess(float(C.mbg_p_alive(P, 0, 0.0, 30.0)), 1.0)

    def test_gamma_gamma_recovery_and_shrinkage(self):
        rng = np.random.default_rng(3)
        p, q, g = 3.0, 4.0, 60.0
        nu = rng.gamma(q, 1 / g, 6000)
        x = rng.integers(1, 10, 6000)
        m = np.array([rng.gamma(p, 1 / v, k).mean() for v, k in zip(nu, x)])
        est = C.fit_gg(x, m)
        self.assertAlmostEqual(est[0] * est[2] / (est[1] - 1), p * g / (q - 1), delta=0.05 * p * g / (q - 1))
        e = C.gg_expected(est, np.array([1, 50]), np.array([500.0, 500.0]))
        self.assertLess(e[0], e[1])          # fewer purchases → more shrinkage towards the population mean


class Evaluation(unittest.TestCase):
    def test_capture_and_gini(self):
        v = np.array([10.0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(C.lorenz_capture(v, v, 0.1), 1.0)
        self.assertGreater(C.gini(v, v), C.gini(-v, v))

    def test_eta_squared(self):
        self.assertAlmostEqual(SG.eta_squared([0, 0, 1, 1], [1, 1, 5, 5]), 1.0)
        self.assertAlmostEqual(SG.eta_squared([0, 1, 0, 1], [1, 1, 5, 5]), 0.0)

    def test_rfm_score_range(self):
        rng = np.random.default_rng(4)
        F = pd.DataFrame({"recency": rng.random(100), "frequency": rng.random(100), "monetary": rng.random(100)})
        s = SG.rfm_score(F)
        self.assertGreaterEqual(s.min(), 3)
        self.assertLessEqual(s.max(), 15)


class Data(unittest.TestCase):
    def test_manifest(self):
        m = json.loads((ROOT / "data/online-retail/manifest.json").read_text(encoding="utf-8"))
        b = (ROOT / "data/online-retail/invoices.csv.gz").read_bytes()
        self.assertEqual(hashlib.sha256(b).hexdigest(), m["files"]["invoices.csv.gz"])
        self.assertEqual(m["cleaning"]["lines"], 1067371)      # UCI documentation
        self.assertTrue(m["cross_check"]["lines_match"])
        rows = gzip.decompress(b).decode().splitlines()
        self.assertEqual(len(rows) - 1, m["cleaning"]["invoices"])


class Site(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))

    def test_results(self):
        a = self.d["p039"]["alive"]
        self.assertLess(a["auc_bg"], 0.5)                      # P(alive | x = 0) = 1 artefact
        self.assertGreater(a["auc_recency"], a["auc_mbg"])
        s = self.d["p039"]["seasonal"]
        self.assertGreater(s[1]["bias"], 0.2)
        self.assertLess(s[2]["bias"], 0)
        r = self.d["p081"]["ranking"]
        self.assertLess(r["BG/NBD × gama-gama"]["top20"], self.d["p081"]["oracle_top20"])

    def test_component_roots_are_unique(self):
        roots = re.findall(r"^\s+\['([a-z0-9-]+)',", (ROOT / "frontend/science/main.js").read_text(), re.M)
        self.assertEqual(len(roots), len(set(roots)), [r for r in roots if roots.count(r) > 1])


if __name__ == "__main__":
    unittest.main()
