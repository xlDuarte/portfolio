"""Phase 9b: attribute control charts (#015) and Bernoulli CUSUM with measured run lengths (#092)."""
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np

from quality import spc as Q

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "quality-9b.json"


class Charts(unittest.TestCase):
    def test_binomial_data_shows_no_overdispersion(self):
        rng = np.random.default_rng(0)
        n = rng.integers(5, 40, 300)
        d = rng.binomial(n, 0.07)
        bb = Q.fit_betabinom(n, d)
        self.assertGreater(bb["p_value"], 0.01)
        self.assertAlmostEqual(Q.laney(n, d)["sigma_z"], 1.0, delta=0.15)

    def test_betabinomial_rho_recovered(self):
        rng = np.random.default_rng(1)
        rho, p = 0.06, 0.07
        ab = 1 / rho - 1
        n = rng.integers(10, 40, 2000)
        d = rng.binomial(n, rng.beta(p * ab, (1 - p) * ab, 2000))
        bb = Q.fit_betabinom(n, d)
        self.assertAlmostEqual(bb["rho"], rho, delta=0.015)
        self.assertLess(bb["p_value"], 1e-6)

    def test_runs_test(self):
        clustered = np.repeat([0, 1] * 20, 10)
        self.assertLess(Q.runs_test(clustered)["z"], -5)

    def test_segmentation_finds_change(self):
        rng = np.random.default_rng(2)
        y = np.concatenate([rng.random(400) < 0.15, rng.random(1200) < 0.04]).astype(int)
        st = Q.segment_bernoulli(y)
        self.assertEqual(len(st), 2)
        self.assertLess(abs(st[1] - 400), 75)   # location uncertainty ~ 1/KL ≈ 30 entities here
        self.assertEqual(Q.segment_bernoulli((rng.random(1500) < 0.07).astype(int)), [0])


class RunLengths(unittest.TestCase):
    def test_cusum_arl0_matches_markov_chain_scale(self):
        # Calibrated threshold must deliver the target in-control ARL within simulation error.
        h = Q.calibrate("cusum", 0.05, 0.10, 300, n_rep=1500, seed=3)
        r = Q.arl("cusum", 0.05, 0.05, 0.10, h, n_rep=1500, length=4000, seed=4)
        self.assertAlmostEqual(r["arl"], 300, delta=4 * r["se"] + 15)

    def test_detection_is_faster_out_of_control(self):
        h = Q.calibrate("cusum", 0.05, 0.10, 300, n_rep=800, seed=5)
        a0 = Q.arl("cusum", 0.05, 0.05, 0.10, h, n_rep=800, length=3000, seed=6)["arl"]
        a1 = Q.arl("cusum", 0.10, 0.05, 0.10, h, n_rep=800, length=3000, seed=6)["arl"]
        self.assertLess(a1, a0 / 3)

    def test_overdispersion_shortens_arl0(self):
        h = Q.calibrate("cusum", 0.07, 0.14, 300, n_rep=800, seed=7)
        a = Q.arl("cusum", 0.07, 0.07, 0.14, h, n_rep=800, length=3000, seed=8)["arl"]
        b = Q.arl("cusum", 0.07, 0.07, 0.14, h, n_rep=800, length=3000, seed=8, rho=0.06)["arl"]
        self.assertLess(b, 0.8 * a)


class Data(unittest.TestCase):
    def test_manifest(self):
        m = json.loads((ROOT / "data/secom/manifest.json").read_text(encoding="utf-8"))
        b = (ROOT / "data/secom/secom_labels.data").read_bytes()
        self.assertEqual(hashlib.sha256(b).hexdigest(), m["files"]["secom_labels.data"])
        self.assertEqual(hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest(), m["cross_check"]["git_blob"])
        self.assertEqual((m["entities"], m["fails"]), (1567, 104))     # UCI documentation


class Site(unittest.TestCase):
    def test_results(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))
        self.assertLess(d["p015"]["betabinom"]["p_value"], 0.001)
        q = d["p092"]
        self.assertEqual(len(q["segments"]), 2)
        a = q["arl"]["2.0"]
        self.assertLess(a["CUSUM de Bernoulli"]["arl"], a["Carta p diária (calibrada)"]["arl"])
        self.assertLess(q["arl0_overdispersed"]["CUSUM de Bernoulli"]["arl"], 0.6 * q["target_arl0"])


if __name__ == "__main__":
    unittest.main()
