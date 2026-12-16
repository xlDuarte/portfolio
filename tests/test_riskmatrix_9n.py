"""Phase 9n: risk matrix judged against expected losses (#086)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from riskmatrix import matrix as RM

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "riskmatrix-9n.json"


class Levels(unittest.TestCase):
    def test_levels_and_bands(self):
        self.assertEqual(list(RM.level([1, 3, 9.9, 10, 99, 100, 1e6], RM.FREQ_EDGES)), [1, 2, 2, 3, 4, 5, 5])
        self.assertEqual(list(RM.band([1, 4, 5, 9, 10, 14, 15, 25])),
                         ["baixo", "baixo", "médio", "médio", "alto", "alto", "crítico", "crítico"])
        c = RM.classify([200, 1], [0.9, 0.01])
        self.assertEqual(list(c["score"]), [25, 1])


class Agreement(unittest.TestCase):
    def test_reversal_and_gap_counts(self):
        score = np.array([25, 15, 15, 4])
        risk = np.array([100.0, 2.0, 30.0, 10.0])   # 15 (risk 2) above 4 (risk 10): reversal; 15 vs 15 at 15×: gap
        a = RM.agreement(score, risk)
        self.assertEqual(a["reversals"], 1)
        self.assertEqual(a["gaps"], 1)
        self.assertEqual(a["pairs"], 6)

    def test_perfect_order(self):
        a = RM.agreement([1, 2, 3, 4], [1, 10, 100, 1000])
        self.assertAlmostEqual(a["tau"], 1.0)
        self.assertEqual(a["reversals"] + a["gaps"], 0)


class Stability(unittest.TestCase):
    def test_far_from_cuts_is_stable(self):
        s = RM.stability([5000, 50], [4000, 1], years=10, n_boot=300)
        self.assertGreater(s[0], 0.99)                    # 500/yr, 80 %: deep inside a cell
        self.assertGreater(s[1], 0.0)

    def test_on_a_cut_is_unstable(self):
        s = RM.stability([300], [60], years=10, n_boot=600)   # 30/yr and 20 %: on both cuts
        self.assertLess(s[0], 0.8)

    def test_hazards_table(self):
        df = pd.DataFrame({"event": ["a"] * 30 + ["b"] * 5, "event_title": ["A"] * 30 + ["B"] * 5,
                           "severe": [True] * 15 + [False] * 15 + [True] * 5})
        h = RM.hazards(df, years=3, min_reports=20)
        self.assertEqual(list(h.index), ["a"])
        self.assertAlmostEqual(h.loc["a", "risk"], 5.0)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def test_bands_partition(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p086"]
        self.assertEqual(sum(b["hazards"] for b in d["bands"]), d["rows"]["hazards"])
        self.assertAlmostEqual(sum(b["risk_share"] for b in d["bands"]), 1.0, places=3)
        self.assertEqual(d["designs"][0]["changed"], 0.0)
        for x in d["reversals"]:
            self.assertGreater(x["higher"]["risk"], 2 * x["lower"]["risk"])
            self.assertLess(x["higher"]["score"], x["lower"]["score"])


if __name__ == "__main__":
    unittest.main()
