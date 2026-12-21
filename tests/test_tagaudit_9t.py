"""Phase 9t: audit of the HAI tag dictionary against the recorded telemetry (#003)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from tagaudit import catalog as C
from tagaudit import dictionary as T

ROOT = Path(__file__).resolve().parents[1]
TAGS = ROOT / "data" / "hai" / "tags.json"
SITE_JSON = ROOT / "site" / "data" / "tagaudit-9t.json"

LAYOUT = """HAI DATA POINTS
                     Range                                                                                 HAI
No      Name                         Unit                         Description
                                                                                                                   22.04
                  Min       Max                                                                    20.07   21.03
                                                                                                                   23.05
 1   P1_B2004           0      10    bar     Heat-exchanger outlet pressure setpoint                √       √       √

 2   P2_VIBTR01      -10        10   um      Shaft displacement near the                             √       √       √
                                               1st mass wheel                                      (VYT02)

 3   P1_PIT01_HH        0     10       bar    Highest outlet pressure                                                √
TOTAL                                                                                                 59      78      86
HAIEND DATA POINTS
"""


class Dictionary(unittest.TestCase):
    def test_layout_parse(self):
        rows = T.parse(LAYOUT)
        self.assertEqual([r["name"] for r in rows], ["P1_B2004", "P2_VIBTR01", "P1_PIT01_HH"])
        self.assertEqual(rows[0]["versions"], ["20.07", "21.03", "22.04+"])
        self.assertEqual(rows[1]["legacy_name"], "VYT02")
        self.assertEqual(rows[1]["description"], "Shaft displacement near the 1st mass wheel")
        self.assertEqual(rows[2]["versions"], ["22.04+"])
        self.assertEqual((rows[1]["min"], rows[1]["max"]), (-10.0, 10.0))

    def test_versioned_dictionary(self):
        tags = json.loads(TAGS.read_text(encoding="utf-8"))["tags"]
        self.assertEqual(len(tags), 87)
        self.assertEqual({v: sum(v in r["versions"] for r in tags) for v in T.VERSIONS},
                         {"20.07": 59, "21.03": 78, "22.04+": 86})          # the report's own total row
        by = {r["name"]: r for r in tags}
        self.assertEqual(by["P2_VIBTR04"]["legacy_name"], "VXT03")
        self.assertEqual(by["P2_SCST"]["description"], "Speed change proportional to frequency change of the STM")
        self.assertEqual(by["P1_B3005"]["max"], 2500.0)


class Catalog(unittest.TestCase):
    def test_match_rules(self):
        d = [{"name": n, "versions": ["21.03"], "legacy_name": lg} for n, lg in
             [("P1_A", None), ("P2_AutoGo", None), ("P2_VIBTR01", "VYT02"), ("P3_LH01", None), ("P2_SCO", None),
              ("P2_SCST", None)]]
        m = C.match(d, ["P1_A", "P2_AutoGO", "P2_VYT02", "P3_LH", "P2_CO_rpm", "P2_NEW"])
        rules = {k: v["rule"] for k, v in m["mapping"].items()}
        self.assertEqual(rules, {"P1_A": "exact", "P2_AutoGo": "case", "P2_VIBTR01": "legacy", "P3_LH01": "instance",
                                 "P2_SCO": "proposed"})
        self.assertEqual((m["doc_only"], m["data_only"]), (["P2_SCST"], ["P2_NEW"]))

    def test_sqrt_law(self):
        dp = np.linspace(10, 2500, 500)
        r = C.sqrt_law(dp, 60 * np.sqrt(dp))
        self.assertAlmostEqual(r["k"], 60.0, places=6)
        self.assertAlmostEqual(r["r2_sqrt"], 1.0, places=9)
        self.assertLess(r["r2_linear"], 0.99)

    def test_valve_lag(self):
        cmd = np.r_[np.zeros(20), np.full(40, 50.0), np.zeros(40)]
        d = pd.DataFrame({"P1_FCV01D": cmd, "P1_FCV01Z": np.r_[np.zeros(3), cmd[:-3]]})
        v = C.valve_pairs(d)[0]
        self.assertEqual((v["best_lag_s"], v["gap"]), (3, 0.0))

    def test_description_issues(self):
        d = [{"name": "P1_FT01", "versions": ["21.03"], "description": "Flow of tank"},
             {"name": "P1_FT03", "versions": ["21.03"], "description": "Flow of tank"},
             {"name": "P2_VTR04", "versions": ["21.03"], "description": "Limit for the sensor P2_VIBTR03"}]
        kinds = sorted(i["kind"] for i in C.description_issues(d))
        self.assertEqual(kinds, ["cross_reference", "duplicate"])

    def test_ranges_boolean(self):
        tags = [{"name": "P1_X", "min": 0.0, "max": 1.0, "unit": "Boolean"}, {"name": "P1_Y", "min": 0.0, "max": 10.0, "unit": "bar"}]
        d = pd.DataFrame({"P1_X": [0, 1, 7, 1], "P1_Y": [-1, 5, 11, 12]})
        r = {x["tag"]: x for x in C.ranges(d, tags, {"P1_X": {"column": "P1_X"}, "P1_Y": {"column": "P1_Y"}})}
        self.assertAlmostEqual(r["P1_X"]["non_boolean"], 0.25)
        self.assertAlmostEqual(r["P1_Y"]["below"] + r["P1_Y"]["above"], 0.75)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p003"]

    def test_inventory_closes(self):
        r, i = self.d["rows"], self.d["inventory"]
        self.assertEqual(r["columns_21_03"], 79)
        self.assertEqual(sum(i["rules"].values()) + len(i["doc_only"]), r["by_version"]["21.03"])
        self.assertEqual(sum(i["rules"].values()) + len(i["data_only"]), r["columns_21_03"])
        self.assertEqual(r["by_version"], r["documented_total_row"])

    def test_attack_points(self):
        rows = self.d["attack_rows"]
        self.assertEqual(sum(k["n"] for k in self.d["attack_kinds"]), len(rows))
        self.assertEqual(len({x["attack"] for x in rows}), 50)
        sco = next(p for p in self.d["attack_points"] if p["point"] == "P2_SCO")
        self.assertEqual(sco["median_rank"], 1.0)
        co = next(k for k in self.d["attack_kinds"] if k["kind"] == "co")
        self.assertEqual(co["moved"], co["n"])


if __name__ == "__main__":
    unittest.main()
