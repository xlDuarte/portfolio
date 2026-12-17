"""Phase 9q: quit rates of federal shop-floor and technical workers (#034)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from attrition import cells as C

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "attrition-9q.json"


def person(series="3414", los="5.0", age="30-34", agency="NV", tenure="1", sched="F", sup="8", vet="N", **kw):
    return {"occupational_series_code": series, "length_of_service_years": los, "age_bracket": age, "agency_code": agency,
            "tenure_code": tenure, "work_schedule_code": sched, "supervisory_status_code": sup, "veteran_indicator": vet, **kw}


class Groups(unittest.TestCase):
    def test_occupation_group(self):
        s = pd.Series(["3414", "8852", "7408", "6907", "9926", "2210", "0856", "0802", "0301", "0610"])
        self.assertEqual(list(C.occupation_group(s)), ["shop_floor", "shop_floor", "blue_service", "blue_service",
                                                       "blue_service", "it", "eng_tech", "eng_tech", "other", "other"])

    def test_fiscal_calendar(self):
        m = pd.Series(["202410", "202412", "202509"])
        self.assertEqual(list(C.months_since_start(m)), [0.5, 2.5, 11.5])
        self.assertEqual(list(C.fiscal_year(m)), [2025, 2025, 2025])


class Prepare(unittest.TestCase):
    def test_population_and_los_shift(self):
        d = pd.DataFrame([person(los="0.3"), person(los="0.5"), person(los="124.7"), person(tenure="3"),
                          person(sched="P"), person(los="12.0", age="55-59", agency="VA", sup="2", vet="Y")])
        shift = pd.Series([0.5 / 12, 11.5 / 12, 0.0, 0.0, 0.0, 0.0])
        c, drops = C.prepare(d, shift)
        self.assertEqual(list(c.index), [0, 5])
        self.assertEqual(drops, {"rows": 6, "not_permanent_full_time": 2, "los_invalid": 1, "hired_during_year": 1,
                                 "age_missing": 0})
        self.assertEqual(c.loc[0, "los"], "<1")
        self.assertEqual(tuple(c.loc[5, ["los", "age", "agency", "supervisor", "veteran"]]), ("10-20", "55+", "va", 1, 1))
        self.assertEqual(c.loc[0, "agency"], "dod")

    def test_quits_and_exposure_cells(self):
        snap = pd.DataFrame([person(los="0.5"), person(los="0.6"), person(los="0.7", series="2210")])
        exp, _ = C.exposure(snap, 2025)
        sep = pd.DataFrame([person(los="1.2", separation_category="QUIT", personnel_action_effective_date_yyyymm="202504",
                                   drp_indicator="Y"),
                            person(los="0.2", separation_category="QUIT", personnel_action_effective_date_yyyymm="202503",
                                   drp_indicator="N"),                               # hired during the year
                            person(los="9.0", separation_category="RETIREMENT - VOLUNTARY",
                                   personnel_action_effective_date_yyyymm="202501", drp_indicator="N")])
        q, drops = C.quits(sep)
        self.assertEqual(drops["hired_during_year"], 1)
        m = C.merge(exp, q)
        shop = m[m["group"] == "shop_floor"].iloc[0]
        self.assertEqual((shop["n"], shop["quits"], shop["drp"], shop["los"]), (2, 1, 1, "<1"))
        self.assertEqual(int(m.loc[m["group"] == "it", "quits"].iloc[0]), 0)
        self.assertEqual(C.orphan_quits(exp, q), 0)


class Metrics(unittest.TestCase):
    def test_deviance(self):
        self.assertAlmostEqual(C.poisson_deviance([0, 3, 5], [0.0001, 3, 5]), 2 * 0.0001, places=6)
        self.assertGreater(C.poisson_deviance([0, 3, 5], [1, 1, 1]), 0)

    def test_capture(self):
        q, n = np.array([10, 0, 0, 0]), np.array([10, 30, 30, 30])
        self.assertAlmostEqual(C.capture(q, np.array([0.9, 0.1, 0.1, 0.1]), n, 0.10), 1.0)
        self.assertAlmostEqual(C.capture(q, np.array([0.0, 0.1, 0.2, 0.3]), n, 0.10), 0.0)

    def test_design_reference_levels(self):
        cells = pd.DataFrame({"group": ["other", "it"], "los": ["10-20", "<1"], "age": ["35-44", "<25"],
                              "agency": ["other", "va"], "supervisor": [0, 1], "veteran": [0, 0]})
        X = C.design(cells)
        self.assertEqual(float(X.iloc[0].sum()), 0.0)
        self.assertEqual(float(X.loc[1, "it_x_los_<1"]), 1.0)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p034"]

    def test_totals(self):
        r = self.d["rows"]
        self.assertEqual(sum(x["n"] for x in r["by_fy"]), r["person_years"])
        self.assertEqual(sum(x["quits"] for x in r["by_fy"]), r["quits"])
        self.assertEqual(sum(x["quits"] for x in self.d["by_year"]), r["quits"])
        self.assertTrue(all(x["drp"] == 0 for x in r["by_fy"] if x["fy"] < 2025))
        self.assertLess(r["drops"]["orphan_quits"], 0.001 * r["quits"])

    def test_tenure_gradient_and_cell_floor(self):
        for g in ("shop_floor", "it"):
            rates = [x["rate"] for x in self.d["los_curve"] if x["group"] == g]
            self.assertEqual(len(rates), 7)
            self.assertGreater(rates[0], 5 * rates[-1])
        self.assertTrue(all(x["n"] >= self.d["rows"]["min_published_cell"] for x in self.d["los_curve"]))

    def test_intervals(self):
        for r in self.d["rate_ratios"]:
            self.assertLessEqual(r["lo"], r["rr"])
            self.assertLessEqual(r["rr"], r["hi"])
        s = self.d["oot_summary"]
        self.assertLessEqual(s["hgb_minus_glm_ci"][0], s["hgb_minus_glm"])
        self.assertLessEqual(s["hgb_minus_glm"], s["hgb_minus_glm_ci"][1])
        for r in self.d["out_of_time"]:
            self.assertEqual(r["methods"]["base"]["deviance_explained"], 0.0)


if __name__ == "__main__":
    unittest.main()
