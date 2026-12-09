"""Phase 8b: state-space volume forecasts (#027), hierarchical reconciliation (#062), MMPP arrivals (#065)."""
import gzip
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
from scipy import stats

from planning import arrivals as A
from planning import hierarchy as H
from planning import statespace as SS

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "planning-8b.json"


class StateSpace(unittest.TestCase):
    def test_ar_cumulative_forecast(self):
        rng = np.random.default_rng(0)
        d = rng.normal(0, 1, 3000)
        for t in range(2, len(d)):
            d[t] += 0.5 * d[t - 1] - 0.2 * d[t - 2]
        m, s = SS.ar_cum_forecast(d, 2, 3)
        self.assertAlmostEqual(s[0], 1.0, delta=0.05)          # one-step sd = innovation sd
        # two steps: Var(e1 + (1 + φ1) e0) = 1 + (1 + φ1)²
        self.assertAlmostEqual(s[1], np.sqrt(1 + 1.5 ** 2), delta=0.08)

    def test_var_matches_sigma_at_one_step(self):
        rng = np.random.default_rng(1)
        D = rng.multivariate_normal([0, 0], [[1, 0.5], [0.5, 2]], 2000)
        m, s = SS.var_cum_forecast(D, 1, 2)
        self.assertAlmostEqual(s[0], 1.0, delta=0.06)
        self.assertAlmostEqual(s[1], np.sqrt(2.0), delta=0.08)  # white noise: variances add

    def test_cross_correlation_finds_lead(self):
        rng = np.random.default_rng(2)
        b = rng.normal(size=2000)
        a = np.roll(b, 2) + 0.3 * rng.normal(size=2000)
        cc = SS.cross_correlation(a, b, 4)
        self.assertEqual(max(cc, key=cc.get), 2)


class Hierarchy(unittest.TestCase):
    def setUp(self):
        self.groups = ["B1", "B1", "B2", "B2", "B2"]
        self.S, self.levels, self.brands = H.summing_matrix(self.groups)

    def test_summing_matrix(self):
        self.assertEqual(self.S.shape, (1 + 2 + 5, 5))
        np.testing.assert_array_equal(self.S[0], np.ones(5))
        np.testing.assert_array_equal(self.S[2], [0, 0, 1, 1, 1])

    def test_ses_matches_recursion(self):
        y = np.array([[3.0], [5.0], [4.0], [6.0]])
        f, a, r = H.ses(y, np.array([0.3]))
        lvl = 3.0
        for v in y[1:, 0]:
            lvl += 0.3 * (v - lvl)
        self.assertAlmostEqual(f[0], lvl)

    def test_reconciled_forecasts_are_coherent_and_projections(self):
        rng = np.random.default_rng(3)
        Yb = rng.poisson(20, (80, 5)).astype(float)
        Y = Yb @ self.S.T
        base, _, resid = H.ses(Y)
        rec = H.reconcile(self.S, base, resid, Yb)
        rec.pop("_lambda")
        for m, v in rec.items():
            if m == "base":
                continue
            self.assertAlmostEqual(v[0], v[3:].sum(), places=8, msg=m)        # total = Σ SKUs
            self.assertAlmostEqual(v[1], v[3:5].sum(), places=8, msg=m)       # brand = Σ its SKUs
        coherent = self.S @ np.array([1.0, 2, 3, 4, 5])
        for W in (np.ones(8), self.S.sum(1), H.shrink_cov(resid)[0]):
            np.testing.assert_allclose(self.S @ H.g_matrix(self.S, W) @ coherent, coherent, atol=1e-8)

    def test_shrinkage(self):
        rng = np.random.default_rng(4)
        E = rng.normal(size=(40, 30))
        W, lam = H.shrink_cov(E)
        self.assertTrue(0 <= lam <= 1)
        self.assertGreater(lam, 0.5)                                         # independent noise → strong shrink
        self.assertGreater(np.linalg.eigvalsh(W).min(), 0)


class Arrivals(unittest.TestCase):
    def test_mmpp_recovers_parameters(self):
        rng = np.random.default_rng(5)
        r = np.full(20000, 30.0)
        m = A.MMPP(2)
        m.lam, m.P, m.pi = np.array([0.7, 1.5]), np.array([[0.98, 0.02], [0.05, 0.95]]), np.array([0.5, 0.5])
        y = m.simulate(r, rng)
        f = A.MMPP(2).fit(y, r)
        np.testing.assert_allclose(f.lam, [0.7, 1.5], atol=0.02)
        np.testing.assert_allclose(np.diag(f.P), [0.98, 0.95], atol=0.01)

    def test_single_state_quantile_is_poisson(self):
        mu = np.array([[5.0], [40.0], [300.0]])
        q = A.mixture_quantile(np.ones((3, 1)), mu, 0.99)
        np.testing.assert_array_equal(q, stats.poisson.ppf(0.99, mu[:, 0]))

    def test_poisson_dispersion_is_one(self):
        rng = np.random.default_rng(6)
        r = 20 + 10 * np.sin(np.linspace(0, 20, 50000))
        idc = A.idc_resid(rng.poisson(r).astype(float), r, [1, 10, 100])
        for v in idc.values():
            self.assertAlmostEqual(v, 1.0, delta=0.1)


class Data(unittest.TestCase):
    def test_hier_sales_manifest(self):
        m = json.loads((ROOT / "data/hier-sales/manifest.json").read_text(encoding="utf-8"))
        b = (ROOT / "data/hier-sales/pasta_daily.csv.gz").read_bytes()
        self.assertEqual(hashlib.sha256(b).hexdigest(), m["files"]["pasta_daily.csv.gz"])
        lines = gzip.decompress(b).decode().splitlines()
        self.assertEqual(len(lines) - 1, m["days"])
        self.assertEqual(len(lines[0].split(",")) - 1, 118)

    def test_azure_manifest(self):
        m = json.loads((ROOT / "data/azure-llm/manifest.json").read_text(encoding="utf-8"))
        p = ROOT / "data/azure-llm/code_counts_1s.csv.gz"
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), m["derived"]["code_counts_1s.csv.gz"])
        rows = gzip.decompress(p.read_bytes()).decode().splitlines()[2:]
        self.assertEqual(len(rows), m["seconds"])
        self.assertEqual(sum(int(r.split(",")[1]) for r in rows), m["requests"])


class SiteJSON(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))

    def test_forgings(self):
        s = self.d["p027"]["scores"]
        self.assertGreater(s["tendência local"]["12"]["crps"], s["passeio aleatório"]["12"]["crps"])
        self.assertLess(self.d["p027"]["irregular_share"], 1e-3)

    def test_hierarchy(self):
        r = self.d["p062"]["mint_rel"]
        self.assertLess(r["base"]["total"]["ci"][1], 0)
        self.assertGreater(r["bottom-up"]["total"]["ci"][0], 0)

    def test_traffic(self):
        t = self.d["p065"]["test"]
        mm = next(k for k in t if k.startswith("MMPP"))
        self.assertGreater(t["Poisson com ciclo diário (NHPP)"]["exceed99"], 0.2)
        self.assertGreater(t[mm]["log_score"], t["Binomial negativa com ciclo"]["log_score"])
        self.assertGreater(self.d["p065"]["logscore_diff_ci"][0], 0)


if __name__ == "__main__":
    unittest.main()
