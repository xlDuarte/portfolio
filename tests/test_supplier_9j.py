"""Phase 9j: supplier scorecard with funnel plots and empirical Bayes (#091)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from supplier import scorecard as S

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "supplier-9j.json"
HAS_OLIST = (S.RAW / "olist_orders_dataset.csv").exists()


class Scorecard(unittest.TestCase):
    def test_gamma_poisson_recovers_shape(self):
        rng = np.random.default_rng(0)
        E = rng.uniform(1, 30, 4000)
        lam = rng.gamma(2.0, 1 / 2.0, 4000)                  # shape 2, mean 1
        O = rng.poisson(E * lam)
        self.assertAlmostEqual(S.fit_gamma_poisson(O, E), 2.0, delta=0.25)

    def test_posterior_shrinks_small_samples_more(self):
        post = S.posterior(pd.Series([3, 30]), pd.Series([1.0, 10.0]), a=1.0)
        self.assertLess(post["post_mean"].iloc[0], post["post_mean"].iloc[1])   # same raw ratio 3, less data
        self.assertTrue((post["post_lo"] < post["post_mean"]).all() and (post["post_mean"] < post["post_hi"]).all())

    def test_bh_matches_definition(self):
        p = np.array([0.001, 0.01, 0.02, 0.04, 0.5])
        q = S.bh(p)
        np.testing.assert_allclose(q, [0.005, 0.025, 1 / 30, 0.05, 0.5])

    def test_funnel_limits_cover(self):
        E = np.array([2.0, 20.0, 200.0])
        lo, hi = S.funnel_limits(E, 0.95)
        for e, l, h in zip(E, lo, hi):
            inside = stats.poisson.cdf(round(h * e), e) - stats.poisson.cdf(round(l * e) - 1, e)
            self.assertGreaterEqual(inside, 0.95)
        lo2, hi2 = S.funnel_limits(E, 0.95, phi=4.0)
        self.assertTrue((hi2 > 1).all() and (hi2[2] < hi2[0]))

    def test_overdispersion_null(self):
        rng = np.random.default_rng(1)
        E = rng.uniform(5, 50, 500)
        p = np.full(500, 0.1)
        s = pd.DataFrame({"E": E, "O": rng.poisson(E), "V": E * (1 - p)})
        od = S.overdispersion(s)
        self.assertLess(od["phi"], 1.6)
        self.assertLess(od["tau2"], 0.05)


@unittest.skipUnless(HAS_OLIST, "Olist CSVs not fetched")
class OlistData(unittest.TestCase):
    def test_counts(self):
        d, log = S.orders()
        self.assertEqual(log["single_seller"], 96305)
        self.assertAlmostEqual(d["late"].mean(), 0.0912, delta=0.001)


class Published(unittest.TestCase):
    def test_numbers(self):
        d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p091"]
        rows = {r["pred"]: r for r in d["validation"]["rows"]}
        self.assertLess(rows["Bayes empírico de 2017"]["wmse"], rows["razão bruta de 2017"]["wmse"])
        self.assertGreater(d["validation"]["gain_wmse"]["ci"][0], 0)
        self.assertGreater(d["overdispersion"]["A"]["phi"], 2)
        self.assertGreaterEqual(d["funnel"]["outside"]["998"], d["funnel"]["outside"]["998_phi"])
        self.assertNotIn("seller_id", json.dumps(d))


if __name__ == "__main__":
    unittest.main()
