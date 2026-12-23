"""Phase 9s: NSW job-training experiment against non-experimental estimators (#001)."""
import gzip
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from training_effect import estimators as E

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "lalonde"
SITE_JSON = ROOT / "site" / "data" / "training-9s.json"


class Data(unittest.TestCase):
    def test_manifest_hashes_and_counts(self):
        m = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
        for name, f in m["files"].items():
            raw = gzip.decompress((DATA / name).read_bytes())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), f["csv_sha256"], name)
        nsw = pd.read_csv(DATA / "nsw_dw.csv.gz")
        self.assertEqual(nsw["treat"].value_counts().to_dict(), {0: 260, 1: 185})
        self.assertEqual(len(pd.read_csv(DATA / "cps_controls.csv.gz")), 15992)
        self.assertEqual(len(pd.read_csv(DATA / "psid_controls.csv.gz")), 2490)
        g = nsw.groupby("treat")["re78"].mean()
        self.assertAlmostEqual(g[1] - g[0], 1794.34, delta=0.5)   # the benchmark of the literature
        lal = pd.read_csv(DATA / "nsw.csv.gz")
        self.assertEqual(lal["treat"].value_counts().to_dict(), {0: 425, 1: 297})


def toy(n=4000, effect=1000.0, seed=0):
    """Selection on observables: treatment depends on x, outcome on x and treatment."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    p = 1 / (1 + np.exp(-(-1.5 + 1.2 * x)))
    t = rng.random(n) < p
    d = pd.DataFrame({"age": 30 + 5 * x, "education": 10 + rng.integers(0, 3, n), "black": 0, "hispanic": 0,
                      "married": 0, "nodegree": 0, "re74": np.maximum(0, 3000 + 2000 * x + rng.normal(0, 300, n)),
                      "re75": np.maximum(0, 3000 + 2000 * x + rng.normal(0, 300, n)), "treat": t.astype(int)})
    d["re78"] = 4000 + 2500 * x + effect * t + rng.normal(0, 500, n)
    return d


class Estimators(unittest.TestCase):
    def test_adjusted_estimators_recover_effect(self):
        d = toy()
        ps = E.propensity(d)
        for f in (E.ipw_att(d, ps), E.aipw_att(d, ps), E.ols(d)):
            self.assertAlmostEqual(f, 1000, delta=150)
        self.assertGreater(E.diff_means(d), 2000)

    def test_trim_keeps_all_treated(self):
        d = toy()
        ps = E.propensity(d)
        keep = E.trim_to_overlap(d, ps)
        self.assertTrue(keep[d["treat"].values == 1].all())
        c = (d["treat"].values == 0) & keep
        self.assertGreaterEqual(ps[c].min(), ps[d["treat"].values == 1].min())

    def test_matching_and_strata_on_known_structure(self):
        d = toy(seed=3)
        ps = E.propensity(d)
        self.assertAlmostEqual(E.match_att(d, ps), 1000, delta=300)
        self.assertAlmostEqual(E.stratified_att(d, ps, 10), 1000, delta=350)

    def test_features_drop(self):
        d = toy(50)
        self.assertNotIn("u74", E.features(d, drop=("re74",)))
        self.assertNotIn("educ_re74", E.features(d, drop=("re74",)))
        self.assertIn("u75", E.features(d, drop=("re74",)))

    def test_smd_and_ess(self):
        d = toy(seed=5)
        self.assertGreater(abs(E.smd(d)["age"]), 0.3)
        self.assertAlmostEqual(E.ess(np.ones(10)), 10.0)
        self.assertAlmostEqual(E.ess(np.r_[1.0, np.zeros(9)]), 1.0)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p001"]

    def test_benchmark_and_naive(self):
        b = self.d["benchmark"]
        self.assertAlmostEqual(b["att"], 1794.34, delta=0.5)
        self.assertLess(b["ci"][0], b["att"])
        self.assertLess(self.d["main"]["cps"]["estimates"]["diff"]["att"], -8000)
        self.assertLess(self.d["main"]["psid"]["estimates"]["diff"]["att"], -15000)

    def test_intervals_contain_points(self):
        for block in ("main", "placebo", "lalonde"):
            for row in self.d[block].values():
                for k, e in row["estimates"].items():
                    if e["ci"]:
                        self.assertLessEqual(e["ci"][0], e["att"], (block, k))
                        self.assertLessEqual(e["att"], e["ci"][1], (block, k))
                self.assertIsNone(row["estimates"]["match"]["ci"])

    def test_placebo_story(self):
        p = self.d["placebo"]
        lo, hi = p["exp"]["estimates"]["aipw"]["ci"]
        self.assertTrue(lo < 0 < hi)
        self.assertLess(p["cps"]["estimates"]["aipw"]["ci"][1], 0)


if __name__ == "__main__":
    unittest.main()
