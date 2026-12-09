"""Phase 8a: GARCH, VaR/ES backtests and probabilistic forecasts (#068, #018, #061)."""
import gzip
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
from scipy import integrate, stats

from markets import data as D
from markets import forecast as FC
from markets import risk as R

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "markets-8a.json"


def _simulate_garch(n, w, a, b, nu, seed):
    rng = np.random.default_rng(seed)
    s2, r = w / (1 - a - b), np.empty(n)
    for t in range(n):
        r[t] = np.sqrt(s2) * rng.standard_t(nu) * R.t_scale(nu)
        s2 = w + a * r[t] ** 2 + b * s2
    return r


class Garch(unittest.TestCase):
    def test_variance_recursion(self):
        g = R.Garch(0.1, 0.05, 0.1, 0.85)
        r = np.array([0.5, -1.2, 0.3, 2.0, -0.7])
        s = [1.3]
        for x in r:
            s.append(0.05 + 0.1 * (x - 0.1) ** 2 + 0.85 * s[-1])
        np.testing.assert_allclose(g.variance(r, s2_0=1.3), s)

    def test_fit_recovers_parameters(self):
        r = _simulate_garch(4000, 0.05, 0.08, 0.90, 6.0, 0)
        g = R.fit_garch(r, "t")
        self.assertLess(abs(g.alpha + g.beta - 0.98), 0.02)
        self.assertLess(abs(g.nu - 6.0), 1.5)


class Distributions(unittest.TestCase):
    def test_unit_variance_t(self):
        nu = 5.0
        v = integrate.quad(lambda x: x ** 2 * stats.t.pdf(x / R.t_scale(nu), nu) / R.t_scale(nu), -np.inf, np.inf)[0]
        self.assertAlmostEqual(v, 1.0, places=5)

    def test_expected_shortfall(self):
        for nu in (None, 4.0, 10.0):
            q = R.q_std(0.01, nu)
            if nu is None:
                pdf = stats.norm.pdf
            else:
                s = R.t_scale(nu)
                pdf = lambda x, s=s, nu=nu: stats.t.pdf(x / s, nu) / s  # noqa: E731
            num = integrate.quad(lambda x: x * pdf(x), -np.inf, q)[0] / 0.01
            self.assertAlmostEqual(R.es_std(0.01, nu), num, places=4)

    def test_crps_normal_matches_integral(self):
        y, mu, sd = 0.7, 0.2, 1.3
        num = integrate.quad(lambda x: (stats.norm.cdf(x, mu, sd) - (x >= y)) ** 2, -20, 20, points=[y])[0]
        self.assertAlmostEqual(float(R.crps_normal(y, mu, sd)), num, places=5)


class Backtests(unittest.TestCase):
    def test_kupiec_exact_rate(self):
        hits = np.zeros(1000, bool)
        hits[::100] = True
        self.assertGreater(R.kupiec(hits, 0.01)["p"], 0.99)
        self.assertLess(R.kupiec(hits, 0.05)["p"], 0.001)

    def test_christoffersen_detects_clusters(self):
        hits = np.zeros(2000, bool)
        hits[[100, 101, 102, 500, 501, 502, 900, 901, 902, 1500, 1501, 1502]] = True
        self.assertLess(R.christoffersen(hits)["p"], 0.01)
        spread = np.zeros(2000, bool)
        spread[::170] = True
        self.assertGreater(R.christoffersen(spread)["p"], 0.2)

    def test_z2_centred_when_model_is_right(self):
        rng = np.random.default_rng(1)
        T, sd = 20000, np.full(20000, 1.5)
        r = rng.standard_normal(T) * sd
        var, es = -sd * R.q_std(0.025, None), -sd * R.es_std(0.025, None)
        z = R.acerbi_z2(r, var, es, 0.025, np.zeros(T), sd, np.full(T, np.nan), n_sim=200)
        self.assertLess(abs(z["z2"]), 0.1)
        self.assertTrue(0.05 < z["p"] < 0.95)

    def test_diebold_mariano_sign(self):
        rng = np.random.default_rng(2)
        e1, e2 = rng.normal(0, 2, 500), rng.normal(0, 1, 500)
        self.assertGreater(R.diebold_mariano(e1, e2)["stat"], 3)


class Forecast(unittest.TestCase):
    def test_random_walk_intervals_cover(self):
        rng = np.random.default_rng(3)
        y = np.exp(np.cumsum(rng.normal(0, 0.03, 600)))
        o = FC.rolling(y, range(300, 580, 2), horizons=(1, 6), window=None)
        for h in (1, 6):
            sc = FC.scores(o["passeio aleatório"][h])
            self.assertLess(abs(sc["cov80"] - 0.8), 0.1)


class VersionedFx(unittest.TestCase):
    def test_manifest(self):
        man = json.loads((ROOT / "data/fx/manifest.json").read_text(encoding="utf-8"))
        raw = gzip.decompress(D.FX.read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), man["files"]["usdbrl_daily.csv"])
        s = D.usdbrl()
        self.assertEqual(len(s), man["rows"] - man["missing"])
        self.assertTrue(1.0 < s.loc["2010-01-04"] < 2.0)       # the real was about 1.72 per dollar then


@unittest.skipUnless(D.fred_md_available(), "FRED-MD not fetched (python scripts/fetch_hf.py fetch fred-md)")
class FredMd(unittest.TestCase):
    def test_ppi_metals(self):
        y = D.fred_md("PPICMM")
        self.assertEqual(str(y.index[0].date()), "1959-01-01")
        self.assertGreater(y.iloc[-1], y.iloc[0])


@unittest.skipUnless(SITE_JSON.exists(), "site JSON not built")
class SiteJSON(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))

    def test_fx(self):
        up = self.d["p068"]["tails"]["dólar sobe"]
        self.assertGreater(up["GARCH t"]["0.01"]["kupiec_p"], 0.05)
        self.assertLess(up["constante"]["0.01"]["christoffersen_p"], 0.05)
        pt = self.d["p068"]["point"]
        self.assertGreaterEqual(pt["Holt-Winters"]["21"]["rmse_pct"], pt["passeio aleatório"]["21"]["rmse_pct"])

    def test_stocks(self):
        s = self.d["p018"]["stocks"]
        for sym in s:
            self.assertGreaterEqual(s[sym]["constante"]["0.01"]["rate"], s[sym]["GARCH t"]["0.01"]["rate"])

    def test_metals(self):
        sc = self.d["p061"]["scores"]
        self.assertGreater(sc["Holt-Winters"]["12"]["crps"], sc["passeio aleatório"]["12"]["crps"])


if __name__ == "__main__":
    unittest.main()
