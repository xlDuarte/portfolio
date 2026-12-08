"""Phase 6d: Hu moments on hand silhouettes and photometric stereo (#072, #075)."""
import json
import unittest
from pathlib import Path

import cv2
import numpy as np

from perception import gestures as GE
from perception import relief as RE

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "vision-6d.json"


def _hand():
    """An L-shaped silhouette: not symmetric, so rotations are distinguishable by non-invariant descriptors."""
    m = np.zeros((120, 120), np.uint8)
    cv2.rectangle(m, (40, 20), (60, 100), 1, -1)
    cv2.rectangle(m, (40, 80), (95, 100), 1, -1)
    cv2.circle(m, (50, 20), 12, 1, -1)
    return m


class HuMoments(unittest.TestCase):
    def test_hu_is_rotation_and_scale_invariant(self):
        m = _hand()
        h0 = GE.hu(m)
        for ang, sc in ((90, 1.0), (180, 1.0), (37, 1.0), (0, 2.0)):
            h1 = GE.hu(GE.transform(m, ang, sc))
            np.testing.assert_allclose(h1[:4], h0[:4], atol=0.05)

    def test_normalised_moments_see_rotation(self):
        m = _hand()
        e0, e1 = GE.eta(m), GE.eta(GE.transform(m, 90, 1.0))
        self.assertGreater(np.abs(e0 - e1).max(), 0.01)
        np.testing.assert_allclose(GE.eta(GE.transform(m, 0, 2.0)), e0, atol=0.01)   # but not scale

    def test_upside_down_is_identical_for_hu(self):
        m = _hand()
        np.testing.assert_allclose(GE.hu(np.rot90(m, 2)), GE.hu(m), atol=1e-9)
        self.assertGreater(np.abs(GE.pixels(np.rot90(m, 2)) - GE.pixels(m)).max(), 0.5)


class PhotometricStereo(unittest.TestCase):
    def test_recovers_albedo_and_normals(self):
        rng = np.random.default_rng(0)
        h = RE.height("K")
        rho = RE.albedo(rng, h.shape, 0.7)
        I = RE.render(h, rho, RE.lights(), rng, 0.0)
        r, n = RE.photometric_stereo(I, RE.lights())
        np.testing.assert_allclose(r, rho, atol=1e-9)
        np.testing.assert_allclose(n, RE.normals(h), atol=1e-9)
        self.assertGreater(np.corrcoef(RE.integrate(n).ravel(), h.ravel())[0, 1], 0.999)

    def test_integration_of_a_known_bump(self):
        y, x = np.mgrid[0:64, 0:64]
        h = 3 * np.exp(-((x - 32) ** 2 + (y - 32) ** 2) / 60.0)
        z = RE.integrate(RE.normals(h))
        self.assertGreater(np.corrcoef(z.ravel(), h.ravel())[0, 1], 0.99)

    def test_clean_characters_are_read(self):
        acc = RE.accuracy([0.0], noise=0.005, n_rep=1, seed=1)
        self.assertEqual(acc["estéreo fotométrico"][0], 1.0)
        self.assertEqual(acc["uma luz"][0], 1.0)


@unittest.skipUnless(GE.available(), "HaGRID sample not fetched (python scripts/fetch_hf.py fetch hagrid-sample)")
class HagridData(unittest.TestCase):
    def test_annotations(self):
        df = GE.annotations()
        self.assertEqual(len(df), 24782)      # photos with a single gesture (the rest also show "no_gesture" hands)
        self.assertTrue(set(GE.GESTURES) <= set(df["label"]))


@unittest.skipUnless(SITE_JSON.exists(), "site JSON not built")
class SiteJSON(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))

    def test_relief(self):
        a = self.d["p075"]["accuracy"]["0.01"]
        self.assertEqual(min(a["estéreo fotométrico"]), 1.0)
        self.assertLess(a["luz difusa"][-1], a["uma luz"][-1])

    def test_hu(self):
        inv = self.d["p072"]["invariance"]
        self.assertLess(inv["Hu"]["rotação 90°"], inv["pixels"]["rotação 90°"])
        r = self.d["p072"]["results"]
        self.assertGreater(r["Hu"]["pairs"]["like"]["swap"], r["pixels"]["pairs"]["like"]["swap"])


if __name__ == "__main__":
    unittest.main()
