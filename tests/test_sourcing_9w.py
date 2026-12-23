"""Phase 9w: imported auto parts by municipality, Comex Stat (#007)."""
import gzip
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from autoparts import sourcing as A

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "comexstat"
SITE_JSON = ROOT / "site" / "data" / "sourcing-9w.json"


def table(rows):
    d = pd.DataFrame(rows, columns=["m", "city", "heading", "country", "fob_usd"])
    d["year"], d["month"] = 2015 + d["m"] // 12, d["m"] % 12 + 1
    return A.add_time(d.drop(columns="m").assign(kg=1))


class Lines(unittest.TestCase):
    def test_lines(self):
        t = table([(0, "a", "1", "X", 60), (1, "a", "1", "X", 20), (1, "a", "1", "Y", 20), (12, "a", "1", "Y", 5)])
        L = A.lines(t).set_index("year")
        self.assertAlmostEqual(L.loc[2015, "hhi"], .68)
        self.assertEqual((L.loc[2015, "months"], L.loc[2015, "origins"], L.loc[2015, "top"]), (2, 2, "X"))
        self.assertEqual((L.loc[2016, "hhi"], L.loc[2016, "top"]), (1.0, "Y"))
        self.assertAlmostEqual(A.hhi([1, 1, 1, 1]), .25)

    def test_shift_share_adds_up(self):
        rng = np.random.default_rng(0)
        rows = [(int(rng.integers(0, 24)), rng.choice(list("abcdef")), "1", rng.choice(["China", "X", "Y"]), float(rng.integers(1, 99))) for _ in range(80)]
        s = A.shift_share(table(rows), "China", 2015, 2016)
        self.assertAlmostEqual(s["end"] - s["start"], s["within"] + s["between"] + s["entry"] + s["exit"])

    def test_shift_share_pure_within(self):
        t = table([(0, "a", "1", "China", 10), (0, "a", "1", "X", 90), (12, "a", "1", "China", 50), (12, "a", "1", "X", 50)])
        s = A.shift_share(t, "China", 2015, 2016)
        self.assertAlmostEqual(s["within"], .4)
        self.assertEqual((s["between"], s["entry"], s["exit"]), (0, 0, 0))


class Relationships(unittest.TestCase):
    def test_spells(self):
        t = table([(m, "a", "1", "X", 1) for m in (13, 15, 27, 41)] + [(40, "b", "1", "X", 1), (2, "c", "1", "X", 1), (47, "z", "1", "X", 1)])
        s = A.spells(t).set_index(["city", "start"])
        # 15 -> 27 is 11 silent months (same spell); 27 -> 41 is 13 (new spell)
        self.assertEqual((s.loc[("a", 13), "duration"], s.loc[("a", 13), "over"]), (15, True))
        self.assertFalse(s.loc[("a", 41), "over"])
        self.assertFalse(s.loc[("b", 40), "over"])             # only 7 months observed after it: censored
        self.assertTrue(s.loc[("c", 2), "left"] and not s.loc[("a", 13), "left"])

    def test_panel_uses_only_the_past(self):
        rows = [(m, "a", "1", "X", 9000) for m in range(24, 36)] + [(m, "a", "1", "Y", 9000) for m in (25, 30)] + [(40, "a", "1", "X", 1), (8, "a", "1", "Y", 1)]
        p = A.panel(table(rows + [(47, "q", "1", "Z", 1)]), [36]).set_index("country")
        self.assertEqual((p.loc["X", "lost"], p.loc["Y", "lost"]), (0, 1))
        self.assertEqual((p.loc["X", "months"], p.loc["Y", "recency"], p.loc["Y", "older"]), (12, 5, 0))
        future = A.panel(table(rows + [(m, "a", "1", "Y", 9e6) for m in (37, 44)] + [(47, "q", "1", "Z", 1)]), [36]).set_index("country")
        pd.testing.assert_frame_equal(p[A.FEATURES], future[A.FEATURES])
        self.assertEqual(future.loc["Y", "lost"], 0)


class Published(unittest.TestCase):
    def test_versioned_table(self):
        m = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
        raw = gzip.decompress((DATA / "autoparts-municipal.csv.gz").read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), m["csv_sha256"])
        self.assertTrue(all(a == b for a, b in m["fob_usd_municipal_vs_national"].values()))
        self.assertEqual(len(m["fob_usd_municipal_vs_national"]), 77)

    @unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
    def test_site_json(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p007"]
        m = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
        want = {y: sum(v[1] for k, v in m["fob_usd_municipal_vs_national"].items() if k.endswith(str(y))) for y in range(2015, 2026)}
        self.assertEqual({y["year"]: round(y["value"]) for y in d["years"]}, want)
        c = d["china"]
        self.assertAlmostEqual(c["end"] - c["start"], c["within"] + c["between"] + c["entry"] + c["exit"], places=5)
        for k in d["survival"]["curves"].values():
            self.assertTrue(all(a >= b for a, b in zip(k, k[1:])))
        for x in d["breaks"]["models"].values():
            self.assertTrue(x["auc_ci"][0] < x["auc"] < x["auc_ci"][1])
            self.assertLess(x["brier"], d["breaks"]["brier_base"])


if __name__ == "__main__":
    unittest.main()
