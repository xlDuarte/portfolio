"""Phase 7c: pit stops, delay root causes and competing risks, Pareto routes (#016, #020, #059).

Analytical checks run everywhere on small hand-built cases and the versioned pit stop data. Checks on the BTS
flights skip when the Parquet files are not in data/external/hf/flights2015/ (`python scripts/fetch_hf.py fetch
flights2015`).
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from operations import flights as F
from operations import pitstops as P
from operations import routes as R

ROOT = Path(__file__).resolve().parents[1]
HAS_FLIGHTS = (F.FLIGHTS / "flights.parquet").is_file()


class Pitstops(unittest.TestCase):
    def test_data_and_floor(self):
        df = P.load()
        assert len(df) == 22_829 and df.season.min() == 1994
        q = df.groupby("race").excess.quantile(0.10)
        assert np.allclose(q, 0.0, atol=1e-9)              # the floor is the 10th percentile of each race
        assert (~df.routine).sum() < 0.05 * len(df)

    def test_pert_merge_bias(self):
        rng = np.random.default_rng(1)
        tasks = {k: (0.2, 0.3, 0.6) for k in ("jack_front", "jack_rear", "gun_off", "wheel_off", "wheel_on", "gun_on",
                                               "jack_down", "release")}
        r = P.pert_network(tasks, 100_000, rng)
        mean = (0.2 + 4 * 0.3 + 0.6) / 6
        assert np.isclose(r["pert"], mean * 7)               # jack (max of two equal) + 4 corner tasks + down + release
        assert r["sim_mean"] > r["pert"] + 0.05             # waiting for the slowest of four corners
        same = {k: (v[1] - 1e-9, v[1], v[1] + 1e-9) for k, v in tasks.items()}
        assert abs(P.pert_network(same, 1000, rng)["sim_mean"] - 0.3 * 7) < 1e-6


class Routes(unittest.TestCase):
    def legs(self):
        rng = np.random.default_rng(3)
        nodes = list("ABCDEF")
        out = []
        for o in nodes:
            for d in nodes:
                if o != d and rng.random() < 0.6:
                    for c in ("x", "y"):
                        if rng.random() < 0.6:
                            out.append(R.Leg(o, d, c, (float(rng.integers(50, 300)), float(rng.random())),
                                             {"p40": float(rng.uniform(0.6, 1)), "p15": float(rng.uniform(0.5, 1))}))
        return out

    def test_martins_equals_brute_force(self):
        legs = self.legs()
        conn = lambda a, b: None if a.carrier != b.carrier else (60.0, -np.log(a.meta["p40"]))
        fin = lambda a: (0.0, -np.log(a.meta["p15"]))
        for o in "ABC":
            for t in "DEF":
                for k in (1, 2, 3):
                    m = sorted(np.round(c, 9).tolist() for c, _ in R.martins(legs, o, t, conn, fin, max_legs=k))
                    b = sorted(np.round(c, 9).tolist() for c, _ in R.brute_force(legs, o, t, conn, fin, max_legs=k))
                    assert m == b, (o, t, k)

    def test_pareto_filter(self):
        pts = [(1, 5), (2, 4), (2, 6), (3, 3), (4, 4), (1, 5)]
        assert sorted(R.pareto(pts)) == [(1, 5), (2, 4), (3, 3)]


class CompetingRisks(unittest.TestCase):
    def test_aalen_johansen_matches_hand_count(self):
        # no censoring: the CIF of each cause is the share of subjects with that cause by time t
        exit_ = np.array([1, 2, 2, 3, 4, 5, 6, 7.0])
        cause = np.array([0, 1, 0, 0, 1, 0, 1, 0])
        cif = F.aalen_johansen(np.zeros(8), exit_, cause, 2, np.array([2.0, 4.0, 7.0]))
        assert np.allclose(cif[:, 0], [2 / 8, 3 / 8, 5 / 8]) and np.allclose(cif[:, 1], [1 / 8, 2 / 8, 3 / 8])

    def test_censoring_and_km_bound(self):
        rng = np.random.default_rng(0)
        n = 20_000
        t0, t1, c = rng.exponential(10, n), rng.exponential(20, n), rng.exponential(30, n)
        exit_ = np.minimum.reduce([t0, t1, c])
        cause = np.where(exit_ == c, -1, np.where(t0 < t1, 0, 1))
        cif = F.aalen_johansen(np.zeros(n), exit_, cause, 2, np.array([5.0, 20.0]))
        lam0, lam = 1 / 10, 1 / 10 + 1 / 20
        true0 = lam0 / lam * (1 - np.exp(-lam * np.array([5.0, 20.0])))
        assert np.allclose(cif[:, 0], true0, atol=0.01)
        km0 = 1 - np.exp(-lam0 * np.array([5.0, 20.0]))     # 1 − KM treating the other cause as censoring
        assert (km0 > cif[:, 0]).all()

    def test_binned_matches_exact(self):
        import scripts.build_operations_7c as B
        rng = np.random.default_rng(5)
        n = 5000
        D = pd.DataFrame({"doy": rng.integers(1, 30, n), "exit": rng.integers(0, 18 * 4, n) * 15.0,
                          "cause": rng.integers(-1, 5, n)})
        ev, ce = B.binned(D)
        a = B.aj_counts(ev.sum(0), ce.sum(0))
        e = F.aalen_johansen(np.zeros(n), D.exit.to_numpy(), D.cause.to_numpy(), 5, B.GRID)
        assert np.allclose(a, e, atol=1e-9)


@unittest.skipUnless(HAS_FLIGHTS, "BTS flights not downloaded (python scripts/fetch_hf.py fetch flights2015)")
class Flights(unittest.TestCase):
    def test_counts_and_root_causes_conserve_minutes(self):
        df = F.load()
        assert int(df.CANCELLED.sum()) == 89_884 and int(df.DIVERTED.sum()) == 15_187
        rc = F.root_causes(df)
        assert np.isclose(rc["root"].sum(), rc["own"].sum() + rc["late"].sum())
        assert rc["checks"]["chain_continuity"] > 0.95


class SiteJSON(unittest.TestCase):
    def test_site_json_is_complete(self):
        d = json.loads((ROOT / "site/data/operations-7c.json").read_text(encoding="utf-8"))
        assert {"p016", "p020", "p059"} <= set(d)
        assert np.isclose(sum(d["p020"]["root_share"]), 1, atol=1e-3)
        a = d["p059"]["algorithm_check"]
        assert a["identical"] == a["markets"]
        c = d["p059"]["connections"]
        assert abs(c["pred"] - c["obs"]) < 0.02


if __name__ == "__main__":
    unittest.main()
