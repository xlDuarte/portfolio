"""Phase 6c: eye closure, hard hats and spectral sorting (#074, #071, #078)."""
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np

from materials import spectral as SP
from perception import fatigue as FA
from perception import ppe as PPE

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "vision-6c.json"


class Fatigue(unittest.TestCase):
    def test_runs(self):
        self.assertEqual(FA.runs(np.array([0, 1, 1, 0, 1, 0, 0, 1, 1, 1], bool)), [(1, 2), (4, 1), (7, 3)])
        self.assertEqual(FA.runs(np.zeros(5, bool)), [])

    def test_valley_between_modes(self):
        rng = np.random.default_rng(0)
        r = np.r_[rng.normal(1.0, 0.08, 20000), rng.normal(0.12, 0.05, 1500)]
        self.assertTrue(0.3 < FA.valley(r) < 0.7)

    def test_blinks_and_long_closures(self):
        import pandas as pd
        r = np.ones(120)
        r[10:13] = 0.1                     # 3-frame blink
        r[50:70] = 0.1                     # 20-frame closure, longer than 0.5 s at 30 fps
        df = pd.DataFrame({"clip": 0, "actor": "1001", "emotion": "Neutral", "r": r})
        bl = FA.blinks(df, 0.3)
        self.assertEqual(bl["frames"].tolist(), [3, 20])
        self.assertEqual(bl["blink"].tolist(), [True, False])
        self.assertEqual(int(FA.blink_mask(df, 0.3).sum()), 3)

    def test_versioned_ear_matches_manifest(self):
        man = json.loads((FA.DATA / "manifest.json").read_text(encoding="utf-8"))
        for name, digest in man["files"].items():
            self.assertEqual(hashlib.sha256((FA.DATA / name).read_bytes()).hexdigest(), digest, name)
        df = FA.load()
        self.assertEqual(len(df), man["rows"])
        self.assertEqual(df["actor"].nunique(), 91)
        self.assertAlmostEqual(float(df.groupby("actor")["r"].median().median()), 1.0, places=6)


class Helmet(unittest.TestCase):
    def test_chromaticity_is_exposure_invariant(self):
        rng = np.random.default_rng(1)
        c = rng.uniform(30, 120, (24, 24, 3))
        a, b = PPE.features(c), PPE.features(c * 1.8)
        np.testing.assert_allclose(a["cromaticidade"][[0, 1, 2, 3, 7, 8, 9, 10]],
                                   b["cromaticidade"][[0, 1, 2, 3, 7, 8, 9, 10]], atol=1e-6)
        np.testing.assert_allclose(a["forma"], b["forma"], rtol=1e-6)
        self.assertFalse(np.allclose(a["cor bruta"], b["cor bruta"]))

    def test_jitter_hits_target_iou(self):
        rng = np.random.default_rng(2)
        box = np.array([100.0, 80.0, 140.0, 130.0])
        for t in (0.7, 0.5):
            ious = [PPE.box_iou(box, PPE.jitter(box, t, rng)) for _ in range(20)]
            self.assertLess(abs(np.mean(ious) - t), 0.03)
        np.testing.assert_array_equal(PPE.jitter(box, 1.0, rng), box)


class Spectral(unittest.TestCase):
    def test_response_normalised(self):
        for s in SP.SENSORS:
            W = SP.response(s)
            np.testing.assert_allclose(W.sum(1), 1.0)

    def test_angle_ignores_brightness(self):
        x = np.array([0.2, 0.4, 0.1])
        np.testing.assert_allclose(SP.unit(x), SP.unit(3 * x))

    def test_separable_classes_are_recognised(self):
        """Smooth, distinct synthetic spectra per class with small within-class variation → near-perfect LOSO."""
        rng = np.random.default_rng(3)
        samples = []
        for k, (cls, ids) in enumerate(SP.CLASSES.items()):
            base = 0.3 + 0.2 * np.sin(SP.GRID * (k + 1) * 1.7 + k)
            for sid in ids:
                samples.append({"class": cls, "id": sid, "name": sid, "holdout": False,
                                "refl": base * (1 + rng.normal(0, 0.01)) + rng.normal(0, 0.002, len(SP.GRID))})
        r = SP.loso(samples, "hiperespectral", n_obs=30)
        self.assertGreater(r["balanced"], 0.95)


@unittest.skipUnless(SP.available(), "ECOSTRESS not fetched (python scripts/fetch_hf.py fetch ecostress)")
class EcostressData(unittest.TestCase):
    def test_samples(self):
        s = SP.load()
        self.assertEqual(len(s), 33)
        wood = [x["refl"] for x in s if x["class"] == "madeira"]
        i86, i45 = np.argmin(abs(SP.GRID - 0.86)), np.argmin(abs(SP.GRID - 0.45))
        self.assertTrue(all(w[i86] > 2 * w[i45] for w in wood))       # dry wood: bright in the near infrared


@unittest.skipUnless(PPE.available(), "Hard Hat Workers not fetched (python scripts/fetch_hf.py fetch hard-hat)")
class HardHatData(unittest.TestCase):
    def test_subset(self):
        photos = PPE.load()
        self.assertEqual(len(photos), 1111)
        labels = np.concatenate([p["labels"] for p in photos])
        self.assertEqual(int((labels == 0).sum()), 4159)
        self.assertEqual(int((labels == 1).sum()), 1379)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON not built")
class SiteJSON(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))

    def test_eyes(self):
        d = self.d["p074"]
        self.assertGreater(d["emotion"]["Disgust"]["mean"], d["emotion"]["Neutral"]["mean"])
        self.assertGreater(d["disgust_diff_ci"][0], 0)
        self.assertTrue(5 < d["blinks"][str(d["valley"])]["rate_mean"] < 30)

    def test_helmet(self):
        e = self.d["p071"]["exposure"]
        i = self.d["p071"]["gains"].index(0.3)
        self.assertLess(e["invariantes"]["false_alarm"][i], e["cor bruta"]["false_alarm"][i])   # darkness ≠ bare head
        self.assertGreater(self.d["p071"]["sets"]["invariantes"]["auc"], 0.8)

    def test_spectra(self):
        s = self.d["p078"]["sensors"]
        self.assertGreater(s["hiperespectral"]["1nn"]["balanced"], s["RGB"]["1nn"]["balanced"])
        self.assertEqual(s["hiperespectral"]["1nn"]["recall"][self.d["p078"]["classes"].index("madeira")], 1.0)


if __name__ == "__main__":
    unittest.main()
