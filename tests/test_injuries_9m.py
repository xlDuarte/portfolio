"""Phase 9m: severe injuries in US manufacturing from OSHA Severe Injury Reports (#012)."""
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from injuries import osha as O

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "injuries-9m.json"
MANIFEST = ROOT / "data" / "osha" / "manifest.json"
CACHE = ROOT / "data" / "external" / "osha" / "January2015toNovember2025.csv"


def toy():
    rows = [  # establishment A: reports on day 0, 0 (same day), 100; B: day 10 only; C: day 400 (after last start)
        ("1", "Acme Inc.", "10 Main St", "12345", "2020-01-01"), ("2", "ACME, INC", "10 Main Street", "12345-0001", "2020-01-01"),
        ("3", "Acme Inc", "10 Main St", "12345", "2020-04-10"), ("4", "Beta LLC", "5 Oak Rd", "54321", "2020-01-11"),
        ("5", "Gamma Co", "9 Elm", "11111", "2021-02-05")]
    a = pd.DataFrame(rows, columns=["ID", "Employer", "Address1", "Zip", "d"])
    a["date"] = pd.to_datetime(a["d"])
    a["establishment"] = O.establishment_key(a["Employer"], a["Address1"], a["Zip"])
    return a


class Establishments(unittest.TestCase):
    def test_key_normalizes_suffixes_and_zip(self):
        a = toy()
        self.assertEqual(a.loc[0, "establishment"], a.loc[1, "establishment"])
        self.assertNotEqual(a.loc[0, "establishment"], a.loc[3, "establishment"])

    def test_first_reports_and_censoring(self):
        f = O.first_reports(toy(), "2020-12-31", "2020-12-31")
        self.assertEqual(len(f), 2)                                  # Gamma starts after the last start date
        acme = f[f["Employer"].str.startswith("Acme")].iloc[0]
        self.assertTrue(acme["repeat"])
        self.assertEqual(acme["t"], 100)                             # same-day second report is not a repeat
        beta = f[f["Employer"] == "Beta LLC"].iloc[0]
        self.assertFalse(beta["repeat"])
        self.assertEqual(beta["t"], (pd.Timestamp("2020-12-31") - pd.Timestamp("2020-01-11")).days)


class Survival(unittest.TestCase):
    def test_km_matches_exponential(self):
        rng = np.random.default_rng(0)
        t = rng.exponential(1000, 20_000)
        c = rng.uniform(0, 3000, 20_000)
        e = t <= c
        r = O.km_at(np.minimum(t, c), e, [365])[0]
        self.assertAlmostEqual(r["p"], 1 - np.exp(-0.365), delta=0.01)
        self.assertLess(r["lo"], r["p"])
        self.assertGreater(r["hi"], r["p"])

    def test_poisson_interval(self):
        lo, hi = O.poisson_ci(10)
        self.assertAlmostEqual(lo, 4.795, places=2)                 # Garwood exact interval for k = 10
        self.assertAlmostEqual(hi, 18.39, places=1)
        self.assertEqual(O.poisson_ci(0)[0], 0.0)


@unittest.skipUnless(CACHE.exists(), "OSHA file not downloaded (python scripts/fetch_osha.py)")
class Source(unittest.TestCase):
    def test_hash_and_counts(self):
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(CACHE.read_bytes()).hexdigest(), m["file"]["sha256"])
        a = O.load(CACHE)
        self.assertEqual(len(a) + m["quality"]["federal_state_0_rows"], m["file"]["rows"])


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def test_shapes_and_bounds(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p012"]
        self.assertEqual(sum(y["mfg"] for y in d["injures"]["years"]), d["rows"]["manufacturing"])
        g = d["recurrence"]["groups"]["todas"]["at"]
        self.assertTrue(g[0]["p"] < g[1]["p"] < g[2]["p"])
        self.assertGreater(d["injures"]["mfg_amputation"]["p"], d["injures"]["other_amputation"]["p"])
        self.assertEqual(sum(m["all"] for m in d["heat"]["months"]), d["heat"]["n"])


if __name__ == "__main__":
    unittest.main()
