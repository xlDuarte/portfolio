"""Phase 6b: tracking, monocular distance, calibration and counting (#079, #077, #103, #073)."""
import hashlib
import json
import unittest
from pathlib import Path

import cv2
import numpy as np

from perception import calibration as CAL
from perception import counting as CNT
from perception import kitti as K
from perception import tracking as T

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "perception-6b.json"


class Geometry(unittest.TestCase):
    def test_iou(self):
        a = np.array([[0, 0, 10, 10]])
        self.assertAlmostEqual(T.iou(a, a)[0, 0], 1.0)
        self.assertAlmostEqual(T.iou(a, np.array([[5, 0, 15, 10]]))[0, 0], 50 / 150)
        self.assertEqual(T.iou(a, np.array([[20, 20, 30, 30]]))[0, 0], 0.0)

    def test_box_roundtrip(self):
        b = np.array([12.0, 30.0, 52.0, 60.0])
        np.testing.assert_allclose(T.to_box(T.to_z(b)), b, atol=1e-9)


def _scene(rng, n_frames=40, gap=(18, 20)):
    """Two cars crossing at constant velocity; no detections of car 0 in the gap frames."""
    frames, truth = [], []
    for f in range(n_frames):
        dets, gt = [], []
        for k, (x0, vx) in enumerate(((40.0, 6.0), (300.0, -6.0))):
            x = x0 + vx * f
            box = np.array([x, 100.0, x + 40.0, 130.0])
            gt.append((k, box))
            if not (k == 0 and gap[0] <= f < gap[1]):
                dets.append(np.r_[box + rng.normal(0, 0.5, 4), 9.0])
        frames.append(np.array(dets))
        truth.append(gt)
    return frames, truth


def _gt(truth):
    return [{"box": np.array([b for _, b in g]), "id": np.array([k for k, _ in g]),
             "ign": np.zeros((0, 4)), "dc": np.zeros((0, 4))} for g in truth]


class Tracking(unittest.TestCase):
    def test_perfect_tracks_score_one(self):
        rng = np.random.default_rng(0)
        _, truth = _scene(rng)
        tracks = [(f, k, b) for f, g in enumerate(truth) for k, b in g]
        c = T.clear_mot(_gt(truth), tracks)
        self.assertEqual((c["fp"], c["fn"], c["idsw"]), (0, 0, 0))
        self.assertAlmostEqual(T.summarise([c])["mota"], 1.0)

    def test_identity_switch_counted(self):
        rng = np.random.default_rng(0)
        _, truth = _scene(rng)
        tracks = [(f, (k + (f >= 10)) % 2 if True else k, b) for f, g in enumerate(truth) for k, b in g]
        c = T.clear_mot(_gt(truth), tracks)
        self.assertEqual(c["idsw"], 2)

    def test_sort_bridges_a_gap(self):
        rng = np.random.default_rng(1)
        frames, truth = _scene(rng)
        noise = T.NoiseModel(sd_meas=np.array([0.5, 0.5, 30.0, 0.02]), sd_acc=np.array([0.1, 0.1, 5.0, 0.001]))
        c = T.clear_mot(_gt(truth), T.SORT(noise, min_iou=0.1, max_age=3).run(frames))
        self.assertEqual(c["idsw"], 0)
        c_iou = T.clear_mot(_gt(truth), T.IoUTracker(0.1, max_age=3).run(frames))
        self.assertGreaterEqual(c_iou["idsw"], 1)      # the last box is two steps behind after the gap

    def test_nis_is_chi2_when_model_is_right(self):
        """Simulate the filter's own model; the mean NIS must be close to 4 (the implementation is consistent)."""
        rng = np.random.default_rng(2)
        noise = T.NoiseModel(sd_meas=np.array([1.0, 1.0, 40.0, 0.01]), sd_acc=np.array([0.3, 0.3, 8.0, 0.0005]))
        nis = []
        for _ in range(30):
            x = np.array([200.0, 150.0, 2000.0, 1.3, 2.0, -1.0, 5.0])
            frames = []
            for _ in range(60):
                Q = noise.Q(x[:4])
                x = T._Kalman.F @ x + rng.multivariate_normal(np.zeros(7), Q)
                z = x[:4] + rng.normal(0, noise.sd_meas)
                frames.append(np.r_[T.to_box(z), 9.0][None, :])
            s = T.SORT(noise, min_iou=0.01, max_age=1)
            s.run(frames)
            nis += s.nis[5:]
        self.assertLess(abs(np.mean(nis) - 4.0), 0.4)


class Counting(unittest.TestCase):
    @staticmethod
    def _image(centres, r=18):
        img = np.full((240, 320, 3), (60, 140, 70), np.uint8)
        for c in centres:
            cv2.circle(img, c, r, (200, 170, 120), -1)
        return img

    def test_touching_discs_split_by_watershed(self):
        res = CNT.count(self._image([(100, 120), (136, 120), (240, 60)]), 4.0, 200, 0.6)
        self.assertEqual(res["components"], 2)
        self.assertEqual(res["watershed"], 3)

    def test_separate_discs(self):
        res = CNT.count(self._image([(60, 60), (160, 120), (260, 180)]), 4.0, 200, 0.8)
        self.assertEqual((res["components"], res["area"], res["watershed"]), (3, 3, 3))

    def test_min_gap(self):
        b = np.array([[0, 0, 10, 10], [12, 0, 10, 10], [5, 30, 10, 10]], float)
        self.assertAlmostEqual(CNT.min_gap(b), 2.0)


class Calibration(unittest.TestCase):
    def test_versioned_images_match_manifest(self):
        man = json.loads((CAL.DATA / "manifest.json").read_text(encoding="utf-8"))
        for name, digest in man["files"].items():
            self.assertEqual(hashlib.sha256((CAL.DATA / name).read_bytes()).hexdigest(), digest, name)

    def test_recovers_synthetic_camera(self):
        K_true = np.array([[520.0, 0, 330.0], [0, 520.0, 245.0], [0, 0, 1]])
        rng = np.random.default_rng(3)
        views = []
        for _ in range(12):
            rv = rng.normal(0, 0.3, 3)
            tv = np.array([-100.0, -70.0, 420.0]) + rng.normal(0, 30, 3)
            p, _ = cv2.projectPoints(CAL.board(), rv, tv, K_true, np.zeros(5))
            views.append((p + rng.normal(0, 0.1, p.shape)).astype(np.float32))
        cal = CAL.calibrate(views)
        self.assertLess(abs(cal["params"][0] - 520.0), 2.0)
        self.assertLess(cal["rms"], 0.2)

    def test_real_sample_matches_reference(self):
        L = CAL.corners("left")
        self.assertEqual(len(L), 13)
        cal = CAL.calibrate([L[v] for v in sorted(L)])
        ref = CAL.reference()
        self.assertLess(abs(cal["params"][0] - ref["params"][0]), 2.0)
        self.assertLess(abs(cal["params"][2] - ref["params"][2]), 2.0)


@unittest.skipUnless(K.available(), "KITTI not fetched (python scripts/fetch_git_dataset.py kitti)")
class KittiData(unittest.TestCase):
    def test_sequences(self):
        self.assertEqual(len(K.TRAIN) + len(K.VAL), 21)
        lab = K.labels(1)
        self.assertTrue({"car", "dontcare"} <= set(lab["type"]))
        self.assertAlmostEqual(K.calib(1)["P2"][0, 0], 721.5377, places=3)

    def test_label_box_matches_pinhole_height(self):
        """Box height ≈ f·H/Z for unoccluded cars: the 2D boxes and the LiDAR distances are coherent."""
        lab, f = K.labels(1), K.calib(1)["P2"][0, 0]
        c = lab[(lab["type"] == "car") & (lab["trunc"] == 0) & (lab["occ"] == 0) & (lab["Z"] > 15)]
        ratio = (c["y2"] - c["y1"]) / (f * c["h"] / c["Z"])
        self.assertLess(abs(np.median(ratio) - 1.0), 0.15)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON not built")
class SiteJSON(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))

    def test_tracking(self):
        v = self.d["p079"]["val"]
        self.assertLess(v["sort"]["idsw"], v["centroide"]["idsw"])
        self.assertGreater(v["sort"]["mota"], 0.5)
        lo, hi = v["sort"]["mota_ci"]
        self.assertLessEqual(lo, v["sort"]["mota"])
        self.assertGreaterEqual(hi, v["sort"]["mota"])

    def test_distance(self):
        m = self.d["p077"]["methods"]
        self.assertGreater(m["tamanho"]["within10"], m["solo"]["within10"])
        sd = [v for v in m["solo"]["sd"] if v is not None]
        self.assertGreater(sd[-1], sd[0])                       # ground-plane error grows with distance

    def test_calibration(self):
        p = self.d["p103"]
        self.assertLess(abs(p["left"]["value"][0] - p["reference"]["value"][0]), 2.0)
        self.assertGreater(p["left"]["sd_boot"][0], p["left"]["sd_jac"][0])
        self.assertLess(abs(p["stereo"]["baseline"] - 83.6), 1.0)

    def test_counting(self):
        r = self.d["p073"]["results"]
        self.assertLess(r["watershed"]["contact"]["mae"], r["components"]["contact"]["mae"])


if __name__ == "__main__":
    unittest.main()
