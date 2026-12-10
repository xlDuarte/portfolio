"""Phase 9f: probability of default and calibration (#040), cost-sensitive credit approval (#032)."""
import gzip
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
from sklearn.metrics import brier_score_loss, roc_auc_score

from credit import data as D
from credit import decision as Q
from credit import scoring as S

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "credit-9f.json"


class Scoring(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.p = rng.uniform(0.01, 0.99, 4000)
        self.y = (rng.uniform(size=4000) < self.p).astype(int)      # perfectly calibrated by construction

    def test_delong_matches_auc_and_identity(self):
        s2 = self.p + np.random.default_rng(1).normal(0, 0.2, len(self.p))
        r = S.delong(self.y, self.p, s2)
        self.assertAlmostEqual(r["auc"][0], roc_auc_score(self.y, self.p), places=10)
        self.assertAlmostEqual(r["auc"][1], roc_auc_score(self.y, s2), places=10)
        self.assertLess(r["diff"], 0)
        same = S.delong(self.y, self.p, self.p)
        self.assertAlmostEqual(same["diff"], 0.0)
        self.assertAlmostEqual(same["diff_se"], 0.0, places=10)

    def test_brier_decomposition(self):
        m = S.brier_murphy(self.y, self.p)
        self.assertAlmostEqual(m["brier"], brier_score_loss(self.y, self.p), places=12)
        self.assertLess(abs(m["residual"]), 0.01)
        self.assertLess(m["reliability"], 0.002)

    def test_calibration_line_and_spiegelhalter(self):
        c = S.calibration_line(self.y, self.p)
        self.assertLess(c["slope_ci"][0], 1)
        self.assertGreater(c["slope_ci"][1], 1)
        self.assertLess(c["intercept_ci"][0], 0)
        self.assertGreater(c["intercept_ci"][1], 0)
        self.assertGreater(S.spiegelhalter(self.y, self.p)["p"], 0.01)
        over = 1 / (1 + np.exp(-3 * np.log(self.p / (1 - self.p))))   # overconfident: slope ~ 1/3
        self.assertAlmostEqual(S.calibration_line(self.y, over)["slope"], 1 / 3, delta=0.05)

    def test_capture_and_wilson(self):
        self.assertAlmostEqual(S.capture(self.y, self.y.astype(float), share=self.y.mean()), 1.0, places=2)
        lo, hi = S.wilson(5, 10)
        self.assertLess(lo, 0.5)
        self.assertGreater(hi, 0.5)


class Decision(unittest.TestCase):
    def test_thresholds(self):
        self.assertAlmostEqual(Q.bayes_threshold(), 1 / 6)
        self.assertAlmostEqual(Q.prior_threshold(0.3, 0.3), 1 / 6)
        self.assertGreater(Q.prior_threshold(0.05, 0.3), 0.5)    # rarer bads: accept more

    def test_cost_and_weights(self):
        y = np.array([1, 1, 0, 0])
        self.assertAlmostEqual(Q.cost(y, np.array([False, True, True, False])), (5 + 1) / 4)
        w = Q.weights(y, 0.1, 0.5)
        self.assertAlmostEqual(w[y == 1].sum() / w.sum(), 0.1)

    def test_nadeau_bengio_wider_than_naive(self):
        d = np.random.default_rng(2).normal(0.02, 0.05, 100)
        r = Q.nadeau_bengio(d, 800, 200)
        self.assertGreater(r["se"], d.std(ddof=1) / 10)


class Data(unittest.TestCase):
    def test_manifests(self):
        m = json.loads((ROOT / "data" / "credit-taiwan" / "manifest.json").read_text(encoding="utf-8"))
        raw = gzip.decompress((ROOT / "data" / "credit-taiwan" / D.TW_FILE.name).read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), m["files"][D.TW_FILE.name]["sha256_uncompressed"])
        g = json.loads((ROOT / "data" / "credit-german" / "manifest.json").read_text(encoding="utf-8"))
        for name, f in g["files"].items():
            self.assertEqual(hashlib.sha256((ROOT / "data" / "credit-german" / name).read_bytes()).hexdigest(), f["sha256"])
        self.assertIn("1 = Good", (ROOT / "data" / "credit-german" / "german.doc").read_text())

    def test_counts(self):
        t = D.load_taiwan()
        self.assertEqual(len(t), 30000)
        self.assertEqual(int(t["default"].sum()), 6636)            # 22.12 % of the clients
        d = D.load_german()
        self.assertEqual((len(d), int(d["bad"].sum())), (1000, 300))
        X = D.german_features(d)
        self.assertFalse(any(c.startswith(("status_sex", "foreign")) for c in X.columns))
        Xt = D.taiwan_features(t)
        self.assertFalse(any(c in Xt.columns for c in D.TW_EXCLUDED))


class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))

    def test_default_page(self):
        a = self.d["p040"]
        v = a["variants"]
        self.assertAlmostEqual(v["logística"]["auc"], v["logística, treino balanceado + correção da prevalência"]["auc"], delta=0.002)
        self.assertGreater(v["logística, treino balanceado"]["mean_pred"], 0.4)
        self.assertLess(abs(v["logística, treino balanceado + correção da prevalência"]["mean_pred"] - a["base_rate"]), 0.01)
        self.assertLess(v["boosting sem regularização"]["slope"], 0.5)
        self.assertLess(a["delong"]["diff_ci"][0], 0)
        self.assertGreater(a["delong"]["diff_ci"][1], 0)

    def test_approval_page(self):
        b = self.d["p032"]
        r = {x["rule"]: x for x in b["rules"]}
        self.assertLess(r["Bayes: aceitar se p < 1/6"]["cost"], r["recusar todos"]["cost"])
        self.assertGreater(r["aceitar se p < 0,5"]["cost"], r["recusar todos"]["cost"])
        self.assertAlmostEqual(r["aprovar todos"]["cost"], 1.5)
        s5 = next(s for s in b["prior_shift"] if s["pi"] == 0.05)
        self.assertLess(s5["cost_corrected"], s5["cost_sample"])
        self.assertEqual(b["repeats"] * b["folds"], r["aprovar todos"]["vs_bayes"]["J"])


if __name__ == "__main__":
    unittest.main()
