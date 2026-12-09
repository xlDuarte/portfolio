"""Phase 9c: frequency × severity and Tweedie GLMs with exposure (#025, #026)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import integrate

from actuarial import glm as G

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "actuarial-9c.json"


class Tweedie(unittest.TestCase):
    def test_density_integrates_to_one(self):
        for mu, phi, p in ((2.0, 1.5, 1.5), (100.0, 50.0, 1.8), (0.3, 0.8, 1.3)):
            p0 = np.exp(G.tweedie_loglik(np.array([0.0]), np.array([mu]), phi, p))[0]
            f = lambda y: np.exp(G.tweedie_loglik(np.array([y]), np.array([mu]), phi, p, n_max=200))[0]  # noqa: E731
            mass, _ = integrate.quad(f, 0, mu * 400, limit=800, points=[mu, 20 * mu])
            self.assertAlmostEqual(p0 + mass, 1.0, places=3, msg=(mu, phi, p))

    def test_compound_poisson_gamma_matches_density_at_zero(self):
        rng = np.random.default_rng(0)
        mu, phi, p = 3.0, 2.0, 1.6
        lam = mu ** (2 - p) / (phi * (2 - p))
        n = rng.poisson(lam, 200000)
        self.assertAlmostEqual((n == 0).mean(), np.exp(G.tweedie_loglik(np.array([0.0]), np.array([mu]), phi, p))[0],
                               delta=0.004)

    def test_sklearn_fit_matches_iterated_glm(self):
        rng = np.random.default_rng(1)
        X = np.column_stack([np.ones(4000), rng.normal(size=4000)])
        mu = np.exp(0.5 + 0.3 * X[:, 1])
        lam = mu ** 0.5 / (1.0 * 0.5)
        n = rng.poisson(lam)
        # sum of k gammas with shape α = 1 and scale γ = φ(p−1)μ^(p−1) is one gamma with shape k
        y = np.array([rng.gamma(k * 1.0, 0.5 * m ** 0.5) if k else 0.0 for k, m in zip(n, mu)])
        a = G.fit_tweedie(y, X, np.ones(len(y)), 1.5)
        b = G.fit_glm("tweedie", y, X, var_weights=np.ones(len(y)), var_power=1.5).params
        np.testing.assert_allclose(a, b, atol=1e-4)
        np.testing.assert_allclose(a, [0.5, 0.3], atol=0.08)


class Metrics(unittest.TestCase):
    def test_deviances_vanish_at_truth(self):
        y = np.array([0.0, 1.0, 2.0])
        self.assertAlmostEqual(G.poisson_deviance(y, np.where(y > 0, y, 1e-12)), 0.0, places=6)
        self.assertAlmostEqual(G.gamma_deviance(np.array([1.0, 5.0]), np.array([1.0, 5.0])), 0.0)

    def test_lorenz_gini(self):
        e = np.ones(1000)
        loss = np.zeros(1000)
        loss[-10:] = 1.0
        self.assertGreater(G.lorenz(np.arange(1000.0), e, loss)["gini"], 0.98)
        self.assertAlmostEqual(G.lorenz(np.ones(1000), e, np.ones(1000))["gini"], 0.0, places=6)


class Preparation(unittest.TestCase):
    def test_counts_follow_cost_records(self):
        freq = pd.DataFrame({"IDpol": [1.0, 2.0, 3.0], "ClaimNb": [1, 2, 0], "Exposure": [0.5, 1.4, 1.0],
                             "VehPower": [5, 6, 7], "VehAge": [1, 25, 3], "DrivAge": [30, 45, 70],
                             "BonusMalus": [50, 200, 100], "VehBrand": ["B1", "B2", "B1"],
                             "VehGas": ["Diesel", "Regular", "Diesel"], "Area": ["A", "B", "C"],
                             "Density": [100, 2000, 50], "Region": ["R1", "R2", "R1"]})
        sev = pd.DataFrame({"IDpol": [2.0, 2.0, 9.0], "ClaimAmount": [500.0, 300000.0, 10.0]})
        df = G.prepare(freq, sev)
        self.assertEqual(df["ClaimNb"].tolist(), [0, 2, 0])
        self.assertEqual(df["Exposure"].max(), 1.0)
        self.assertAlmostEqual(df.loc[1, "amount"], 500 + G.CAP_CLAIM)
        X, names, _ = G.design(df)
        self.assertEqual(X.shape[1], len(names))


class Site(unittest.TestCase):
    def test_results(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))
        f, t = d["p025"], d["p026"]
        self.assertLess(f["freq_deviance"]["GLM de Poisson"], f["freq_deviance"]["Taxa única"])
        self.assertGreater(f["bm_elasticity"]["ci"][0], 1.5)
        self.assertTrue(1.3 < t["p_best"] < 1.95)                 # interior maximum of the profile
        self.assertLess(t["gini_diff_ci"][0], 0)
        self.assertGreater(t["gini_diff_ci"][1], 0)
        m = json.loads((ROOT / "data/hf/fremtpl2.json").read_text(encoding="utf-8"))
        self.assertFalse(m["redistribute"])
        self.assertEqual(len(m["revision"]), 40)


if __name__ == "__main__":
    unittest.main()
