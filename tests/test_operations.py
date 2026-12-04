"""Phase 7a: inventory and queues (#002, #094, #019, #013, #067).

Analytical checks run everywhere. Checks on the Olist orders skip when the CSVs are not in data/external/hf/olist/
(they are not versioned: `python scripts/fetch_hf.py fetch olist`).
"""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import unittest

import numpy as np
from scipy import stats

from operations import intermittent as I
from operations import inventory as V
from operations import leadtime as LT
from operations import queues as Q
from operations.data import OLIST, carparts_panel, load_carparts

ROOT = Path(__file__).resolve().parents[1]
HAS_OLIST = (OLIST / "olist_orders_dataset.csv").is_file()


def close(a, b, rel=1e-6, abs_=0.0):
    return abs(a - b) <= max(rel * abs(b), abs_)


# ------------------------------------------------------------------------------------------------ data
class Operations(unittest.TestCase):
    def test_carparts_manifest_and_counts(self):
        man = json.loads((ROOT / "data/carparts/manifest.json").read_text(encoding="utf-8"))
        rda = (ROOT / "data/carparts/carparts.rda").read_bytes()
        assert hashlib.sha256(rda).hexdigest() == man["files"]["carparts.rda"]["sha256"]
        assert len(rda) == man["files"]["carparts.rda"]["bytes"]
        raw = gzip.decompress((ROOT / "data/carparts/carparts.csv.gz").read_bytes())
        assert hashlib.sha256(raw).hexdigest() == man["files"]["carparts.csv.gz"]["sha256_uncompressed"]
        df = load_carparts()
        assert df.shape == (51, 2674)                          # documented: 51 months, 2 674 series
        assert df.index[0] == "1998-01" and df.index[-1] == "2002-03"
        assert (df.fillna(0) >= 0).all().all() and np.allclose(df.fillna(0) % 1, 0)


    def test_carparts_panel(self):
        tr, te, ids = carparts_panel()
        assert tr.shape[1] == 39 and te.shape[1] == 12 and len(ids) == len(tr) == 2404
        assert ((tr > 0).sum(1) >= 2).all()


    # ------------------------------------------------------------------------------------------------ #002
    def test_sbc_classes(self):
        y = np.array([[5, 5, 5, 5, 5, 5],          # smooth: demand every period, constant size
                      [1, 9, 1, 9, 1, 9],          # erratic: every period, CV² = 0.64
                      [0, 0, 3, 0, 0, 3],          # intermittent: ADI 3, constant size
                      [0, 0, 1, 0, 0, 9]], float)  # lumpy
        adi, cv2, lab = I.sbc_class(y)
        assert list(lab) == ["smooth", "erratic", "intermittent", "lumpy"]
        assert close(adi[2] == 3 and cv2[1], 0.64)


    def test_croston_sba_tsb_steady_state(self):
        y = np.tile([0, 4], 200)[None, :].astype(float)        # 4 units every second period: rate 2
        f = I.forecasts(y, alpha=0.1)
        assert close(f["Croston"]["next"][0], 2.0, rel=1e-6)
        assert close(f["SBA"]["next"][0], 2.0 * 0.95, rel=1e-6)
        every = np.full((1, 300), 3.0)
        assert close(I.forecasts(every)["TSB"]["next"][0], 3.0, rel=1e-6)


    def test_levels_and_evaluation(self):
        f, s = np.array([1.0]), np.array([1.0])
        assert I.level_normal(f, s, 0.95)[0] == np.ceil(2 + stats.norm.ppf(0.95) * np.sqrt(2))
        r, p = I.nbinom_params(np.array([2.0]), np.array([4.0]))
        assert I.level_nbinom(f, np.array([np.sqrt(2)]), 0.9)[0] == stats.nbinom.ppf(0.9, r, p)[0]
        # hand-computed: S = 3, last training month 1, test demands 1, 3, 0
        e = I.evaluate_levels([3], np.array([[1.0, 3.0, 0.0]]), np.array([[1.0]]))
        assert close(e["csl"], 2 / 3)               # month 2: 3 − (1 + 3) < 0
        assert close(e["fill"], 3 / 4)              # served 1 + 2 + 0 of 4
        assert close(e["on_hand"], (1 + 0 + 0) / 3)


    # ------------------------------------------------------------------------------------------------ #094
    def test_sS_three_ways_agree(self):
        p = V.nbinom_pmf(1.5, 4.0)
        s, S, c = V.optimal_sS(p, 1, 1.0, 9.0, 10.0)
        g, target, xs = V.value_iteration(p, 1, 1.0, 9.0, 10.0, -15, 40)
        ordered = target != xs
        assert xs[ordered].max() == s and set(target[ordered]) == {S}     # the MDP optimum is this (s, S)
        assert close(g, c, rel=1e-6)
        assert close(V.sS_cost(p, 1, 1.0, 9.0, 10.0, s, S), c, rel=1e-9)


    def test_K_zero_gives_base_stock(self):
        p = V.nbinom_pmf(2.0, 3.0)
        s, S, c = V.optimal_sS(p, 1, 1.0, 9.0, 0.0)
        q = V.convolve_power(p, 2)
        assert S == np.searchsorted(np.cumsum(q), 0.9) and s == S - 1
        assert close(c, V.G_curve(p, 1, 1.0, 9.0, np.array([S]))[0], rel=1e-9)


    def test_simulation_matches_renewal_cost(self):
        p = V.nbinom_pmf(1.0, 2.0)
        s, S, c = V.optimal_sS(p, 1, 1.0, 9.0, 5.0)
        rng = np.random.default_rng(0)
        D = rng.choice(len(p), size=(100, 4000), p=p)
        sim = V.simulate(D, np.full(100, s), np.full(100, S), 1, 1.0, 9.0, 5.0)["cost"] / 4000
        assert abs(sim.mean() - c) < 4 * sim.std(ddof=1) / 10


    # ------------------------------------------------------------------------------------------------ #013 / #067
    def test_erlang_c_known_values(self):
        assert close(Q.erlang_c(1, 0.7), 0.7)
        assert close(Q.erlang_c(2, 1.0), 1 / 3)
        m = Q.mmc(4.0, 5.0, 1)
        assert close(m["wq"], 0.8 / (5 - 4))
        assert close(Q.allen_cunneen(12.0, 5.0, 3, 1.0, 1.0), Q.mmc(12.0, 5.0, 3)["wq"])


    def test_simulator_against_erlang_c_and_little(self):
        rng = np.random.default_rng(1)
        lam, mu, c = 8.0, 5.0, 2
        a = np.cumsum(rng.exponential(1 / lam, 200_000)); s = rng.exponential(1 / mu, 200_000)
        out = Q.simulate(a, s, c)
        w = out["wait"][10_000:]
        assert close(w.mean(), Q.mmc(lam, mu, c)["wq"], rel=0.06)
        L = Q.time_average_in_system(a, out["sojourn"], a[10_000], a[-1])
        lam_hat = (len(a) - 10_000) / (a[-1] - a[10_000])
        assert close(L, lam_hat * out["sojourn"][10_000:].mean(), rel=0.01)


    def test_varying_staff_equals_fixed_when_constant(self):
        rng = np.random.default_rng(2)
        a = np.cumsum(rng.exponential(0.1, 5000)); s = rng.exponential(0.3, 5000)
        fixed = Q.simulate(a, s, 4)["wait"]
        vary = Q.simulate(a, s, lambda h: 4)["wait"]
        assert np.allclose(fixed, vary)


    def test_staff_for_meets_target(self):
        for lam in (2.0, 7.4, 14.0):
            c = Q.staff_for(lam, 5.0, 0.25, 0.2)
            assert Q.p_wait_over(lam, 5.0, c, 0.25) <= 0.2              # meets the target …
            assert c == 1 or Q.p_wait_over(lam, 5.0, c - 1, 0.25) > 0.2   # … and one server fewer does not


    # ------------------------------------------------------------------------------------------------ #019
    def test_lead_time_fit_recovers_lognormal(self):
        rng = np.random.default_rng(3)
        x = rng.lognormal(np.log(10), 0.6, 20_000)
        f = LT.fit(x)
        assert f["best"] == "lognormal"
        assert close(f["models"]["lognormal"]["params"][0], 0.6, rel=0.03)
        assert close(f["models"]["lognormal"]["params"][2], 10, rel=0.03)


    def test_quantile_ci_covers_and_km_without_censoring(self):
        rng = np.random.default_rng(4)
        hits = 0
        for _ in range(200):
            x = rng.exponential(1.0, 400)
            est, lo, hi = LT.quantile_ci(x, 0.9)
            hits += lo <= -np.log(0.1) <= hi
        assert 0.90 <= hits / 200 <= 0.99
        x = rng.exponential(1.0, 1000)
        assert close(LT.km_quantile(x, np.ones_like(x), 0.9), np.quantile(x, 0.9, method="inverted_cdf"))


    # ------------------------------------------------------------------------------------------------ data-dependent
    @unittest.skipUnless(HAS_OLIST, "Olist CSVs not downloaded (python scripts/fetch_hf.py fetch olist)")
    def test_olist_counts_and_quality(self):
        from operations.data import load_orders
        o, rep = load_orders()
        assert rep["orders_raw"] == 99_441
        assert rep["negative_marked_missing"]["total"] == 0
        d = o[o.order_status == "delivered"]
        assert (d.total.dropna() > 0).all()


    def test_site_json_is_complete(self):
        p = ROOT / "site/data/operations.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        assert {"p002", "p094", "p019", "p013", "p067"} <= set(d)
        v = d["p094"]["verify"]
        assert close(v["renewal"]["cost"], v["value_iteration"]["gain"], abs_=1e-4)
        assert abs(v["simulation"]["mean"] - v["renewal"]["cost"]) < 2 * v["simulation"]["ci95"]


if __name__ == "__main__":
    unittest.main()
