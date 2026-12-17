"""Phase 9r: attack alarms on an industrial control system, HAI 21.03 (#035)."""
import json
import unittest
from pathlib import Path

import numpy as np

from otsec import detect as D

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "otsec-9r.json"
ATTACKS = ROOT / "data" / "hai" / "attacks.json"


class Episodes(unittest.TestCase):
    def test_runs_and_merge(self):
        a = np.array([0, 1, 1, 0, 0, 1, 0, 0, 0, 0, 1, 1], bool)
        s, e = D.runs(a)
        self.assertEqual((list(s), list(e)), ([1, 5, 10], [2, 5, 11]))
        s, e = D.alarms(a, merge=3)
        self.assertEqual((list(s), list(e)), ([1, 10], [5, 11]))
        self.assertEqual(len(D.alarms(np.zeros(5, bool))[0]), 0)

    def test_smooth_is_causal(self):
        x = np.r_[np.zeros(10), 10.0, np.zeros(10)]
        m = D.smooth(x, 5)
        self.assertTrue(np.all(m[:10] == 0))
        self.assertAlmostEqual(m[10], 10 / 5)
        self.assertAlmostEqual(m[15], 0.0)


class Evaluate(unittest.TestCase):
    def setUp(self):
        self.y = np.zeros(400, bool)
        self.y[100:120] = True          # attack 1
        self.y[300:310] = True          # attack 2

    def test_onset_found_and_false_alarm(self):
        score = np.zeros(400)
        score[105:110] = 5              # alarm starts inside attack 1
        score[200:205] = 5              # false alarm, outside every window
        r = D.evaluate(score, 1.0, self.y, grace=20, merge=10)
        self.assertEqual((r["found"], r["false_alarms"], r["delays"][0]), (1, 1, 5))
        self.assertEqual(r["delays"][1], None)
        self.assertEqual(r["tp"], 5)
        self.assertEqual(r["tp_pa"], 20)  # point adjustment marks the whole attack

    def test_stuck_alarm_finds_nothing(self):
        score = np.zeros(400)
        score[50:350] = 5               # on before attack 1, through attack 2
        r = D.evaluate(score, 1.0, self.y, grace=20, merge=10)
        self.assertEqual(r["found"], 0)
        self.assertGreaterEqual(r["false_alarms"], 2)
        self.assertEqual(r["tp_pa"], 30)  # yet point adjustment credits both attacks in full

    def test_grace_period(self):
        score = np.zeros(400)
        score[125:127] = 5              # 6 s after attack 1 ends
        self.assertEqual(D.evaluate(score, 1.0, self.y, grace=10, merge=5)["found"], 1)
        self.assertEqual(D.evaluate(score, 1.0, self.y, grace=3, merge=5)["found"], 0)

    def test_pool_rates(self):
        score = np.zeros(400)
        score[105:110] = 5
        p = D.pool([D.evaluate(score, 1.0, self.y, grace=20, merge=10)])
        self.assertAlmostEqual(p["recall_events"], 0.5)
        self.assertEqual(p["false_alarms"], 0)


class Detectors(unittest.TestCase):
    def test_threshold_for_rate(self):
        rng = np.random.default_rng(0)
        s = rng.normal(size=86400 * 2)
        th = D.threshold_for_rate(s, per_day=1.0, merge=60)
        self.assertLessEqual(len(D.alarms(s > th, 60)[0]), 2)

    def test_spe_and_limits(self):
        rng = np.random.default_rng(1)
        t = rng.normal(size=(5000, 1))
        z = np.hstack([t, 2 * t, -t]) + 0.01 * rng.normal(size=(5000, 3))
        spe = D.SPE(z.astype(np.float32), var=0.99, step=1)
        self.assertEqual(spe.k, 1)
        ok, broken = np.array([[1.0, 2.0, -1.0]], np.float32), np.array([[1.0, -2.0, -1.0]], np.float32)
        self.assertLess(spe.score(ok)[0], 0.01)
        self.assertGreater(spe.score(broken)[0], 1.0)
        lim = D.Limits(z.astype(np.float32))
        self.assertLess(lim.score(ok)[0], 0)          # inside the training range
        self.assertGreater(lim.score(np.array([[9.0, 0, 0]], np.float32))[0], 0)


class AttackTable(unittest.TestCase):
    def test_transcription(self):
        a = json.loads(ATTACKS.read_text(encoding="utf-8"))["attacks"]
        self.assertEqual(len(a), 50)
        self.assertEqual([sum(x["file"] == f"test{i}" for x in a) for i in range(1, 6)], [5, 20, 8, 5, 12])
        self.assertEqual(sum(len(x["targets"]) == 2 for x in a), 25)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p035"]

    def test_consistency(self):
        for name, r in self.d["results"].items():
            self.assertEqual(r["attacks"], 50)
            self.assertEqual(sum(f["found"] for f in r["by_file"]), r["found"])
            self.assertLessEqual(r["found_ci"][0], r["found"] / 50)
        self.assertEqual(sum(a["spe30"] for a in self.d["attacks"]), self.d["results"]["spe30"]["found"])
        fam = {f["family"]: f for f in self.d["families"]["spe30"]}
        self.assertEqual(fam["Ataque simples (test1–2)"]["n"] + fam["Dois ataques combinados (test3–5)"]["n"], 50)

    def test_point_adjust_inflates_random(self):
        o = self.d["oracle"]["random"]
        self.assertLess(o["best_f1"], 0.1)
        self.assertGreater(o["best_f1_pa"], 0.5)


if __name__ == "__main__":
    unittest.main()
