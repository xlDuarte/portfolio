"""Phase 7b: disruption exposure, spare-parts kits, tool life (#010, #060, #066, #096).

Analytical checks run everywhere, on small hand-built chains and the versioned car-part and milling data. Checks on
the Willems chains skip when the XML files are not in data/external/willems/ (they are not versioned:
`python scripts/fetch_willems.py`).
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import unittest

import numpy as np
import pandas as pd
from scipy import stats

from operations import kits as K
from operations import machining as M
from operations import networks as N
from operations.data import WILLEMS, carparts_panel, load_milling

ROOT = Path(__file__).resolve().parents[1]
HAS_WILLEMS = (WILLEMS / "01.xml").is_file()


def chain_xml(stages: list[tuple], arcs: list[tuple[str, str]]) -> Path:
    """Write a minimal Willems-format chain. stages: (name, kind, cost, time, demand)."""
    s = "".join(f'<stage stageName="{n}" stageCost="{c}" stageClassification="{k}" stageTime="{t}"'
                + (f' avgDemand="{d}"' if d else "") + ' xPos="0" yPos="0" />' for n, k, c, t, d in stages)
    a = "".join(f'<arc from="{u}" to="{v}" />' for u, v in arcs)
    f = tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False)
    f.write(f"<chain><stages>{s}</stages><arcs>{a}</arcs></chain>")
    f.close()
    return Path(f.name)


# an assembly fed twice by P1 (directly and through T, unequal paths), P2 → M, M → R1 and M → R2
DIAMOND = chain_xml([("P1", "Part", 2, 3, 0), ("P2", "Part", 1, 5, 0), ("T", "Trans", 1, 1, 0),
                     ("M", "Manuf", 4, 2, 0), ("R1", "Retail", 0, 0, 10), ("R2", "Retail", 0, 0, 6)],
                    [("P1", "M"), ("P1", "T"), ("T", "M"), ("P2", "M"), ("M", "R1"), ("M", "R2")])


class Network(unittest.TestCase):
    def setUp(self):
        self.c = N.load_chain(DIAMOND)
        self.ix = {s: i for i, s in enumerate(self.c.stages)}

    def test_flows_values_and_exposure(self):
        c, ix = self.c, self.ix
        f = N.flows(c)
        assert f[ix["M"]] == 16 and f[ix["T"]] == 16 and f[ix["P1"]] == 32   # P1 feeds M twice (direct and via T)
        v = N.rolled_value(c)
        assert v[ix["M"]] == 4 + 2 + (1 + 2) + 1 and v[ix["R1"]] == v[ix["M"]]
        e = N.exposure(c)
        assert np.allclose(e[[ix["P1"], ix["M"]]], 1.0) and np.isclose(e[ix["R1"]], 10 / 16)

    def test_tts_is_thinnest_path_and_ignores_processing_time(self):
        c, ix = self.c, self.ix
        cov = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        k = N.tts_to(c, ix["R1"], cov)
        assert np.isclose(k[ix["P1"]], min(4 + 5, 3 + 4 + 5))   # direct P1 → M is the thinner path
        assert np.isinf(k[ix["R2"]])
        c2 = N.load_chain(DIAMOND); c2.L = c2.L * 3              # longer processing everywhere: same TTS, same sim
        sim = N.simulate_disruption(c2, cov, ix["P1"], 20)["short_days"]
        assert sim[ix["R1"]] == 20 - k[ix["P1"]]

    def test_simulation_matches_closed_form(self):
        c = self.c
        rng = np.random.default_rng(0)
        for trial in range(4):
            cov = rng.integers(1, 6, c.n).astype(float)
            assert N.simulate_disruption(c, cov, -1, 0, horizon=50)["short_days"].sum() == 0
            for i in np.flatnonzero(c.demand == 0):
                for R in (2, 6, 15):
                    sim = N.simulate_disruption(c, cov, int(i), R)["short_days"]
                    for j in c.sinks:
                        assert sim[j] == max(0, R - N.tts_to(c, int(j), cov)[i]), (trial, i, R, j)

    def test_expected_excess_matches_quadrature(self):
        med, sig = 14.0, 0.8
        d = stats.lognorm(sig, scale=med)
        for k in (-3.0, 0.0, 5.0, 14.0, 40.0):
            num = d.expect(lambda r: max(r - k, 0.0), lb=0, ub=np.inf)
            assert np.isclose(N.expected_excess(np.array([k]), med, sig)[0], num, rtol=1e-6)

    def test_lp_brackets_and_beats_simple_policies(self):
        c = self.c
        fail = c.demand == 0
        w = N.flows(c) * N.rolled_value(c)
        B = float((3.0 * w).sum())
        C, lb, ub = N.optimal_cover(c, B, 14.0, 0.8, fail)
        assert (C * w).sum() <= B * (1 + 1e-7) and lb <= ub * (1 + 1e-9) and ub - lb < 0.02 * ub
        uni = np.full(c.n, 3.0)
        assert ub <= N.expected_loss(c, uni, 14.0, 0.8)[fail].sum() + 1e-9
        rng = np.random.default_rng(1)
        for _ in range(30):                                   # no random feasible allocation beats the LP bound
            x = rng.random(c.n); x *= B / (x * w).sum()
            assert N.expected_loss(c, x, 14.0, 0.8)[fail].sum() >= lb - 1e-9

    def test_cycle_rejected(self):
        p = chain_xml([("A", "Part", 1, 1, 0), ("B", "Retail", 0, 0, 1)], [("A", "B"), ("B", "A")])
        with self.assertRaises(ValueError):
            N.load_chain(p)

    # ------------------------------------------------------------------------------------------------ real chains
    @unittest.skipUnless(HAS_WILLEMS, "Willems chains not downloaded (python scripts/fetch_willems.py)")
    def test_willems_manifest_and_counts(self):
        man = json.loads((ROOT / "data/willems/manifest.json").read_text(encoding="utf-8"))
        stages = arcs = 0
        for name, meta in man["files"].items():
            raw = (WILLEMS / name).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
            c = N.load_chain(WILLEMS / name)
            stages += c.n; arcs += sum(len(s) for s in c.succs)
        assert (len(man["files"]), stages, arcs) == tuple(man["expected"][k] for k in ("chains", "stages", "arcs"))

    @unittest.skipUnless(HAS_WILLEMS, "Willems chains not downloaded (python scripts/fetch_willems.py)")
    def test_willems_chain_simulation(self):
        c = N.load_chain(WILLEMS / "03.xml")
        cov = np.random.default_rng(3).integers(2, 9, c.n).astype(float)
        for i in np.flatnonzero(c.demand == 0)[:6]:
            sim = N.simulate_disruption(c, cov, int(i), 20)["short_days"]
            for j in c.sinks:
                k = N.tts_to(c, int(j), cov)[i]
                if np.isfinite(k):
                    assert sim[j] == max(0, 20 - k)


class Kits(unittest.TestCase):
    def test_greedy_equals_dp(self):
        rng = np.random.default_rng(5)
        for _ in range(10):
            g = [K.tail_probs(K.nbinom_pmf(m, m * (1 + 3 * rng.random()), 40)) for m in rng.gamma(1.0, 2.0, 12)]
            for cap in (5, 17, 40):
                assert np.isclose(K.exact_kit(g, cap), K.greedy_kit(g, cap)[1][-1])

    def test_objective_is_expected_units_served(self):
        p = K.nbinom_pmf(2.5, 6.0, 80)
        g = K.tail_probs(p)
        k = np.arange(len(p))
        for s in (0, 1, 3, 7):
            assert np.isclose(g[:s].sum(), (np.minimum(k, s) * p).sum())

    def test_carparts_kit_beats_heuristic_out_of_sample(self):
        tr, te, _ = carparts_panel()
        kmax = int(max(tr.max(), te.max())) + 5
        g = [K.tail_probs(K.nbinom_pmf(y.mean(), y.var(ddof=1), kmax)) for y in tr[:, -12:]]
        s, _ = K.greedy_kit(g, 1000)
        assert s.sum() == 1000
        h = K.heuristic_kit(tr[:, -12:].mean(1), 1000)
        assert K.served(s, te).sum() > K.served(h, te).sum()


class Machining(unittest.TestCase):
    def test_isotonic_and_life(self):
        y = np.array([0.0, 0.2, 0.15, 0.3, 0.28, 0.5])
        iso = M.isotonic(y)
        assert (np.diff(iso) >= -1e-12).all() and np.isclose(iso.sum(), y.sum())
        t = np.arange(6.0)
        assert np.isclose(M.life_at(t, np.array([0, 0.1, 0.2, 0.3, 0.4, 0.5]), 0.25), 2.5)
        assert np.isnan(M.life_at(t, np.array([0, 0.1, 0.1, 0.1, 0.1, 0.1]), 0.3))

    def test_factorial_recovers_known_effects(self):
        rng = np.random.default_rng(9)
        rows = []
        for a, b, c in np.array(np.meshgrid([-1, 1], [-1, 1], [-1, 1])).T.reshape(-1, 3):
            for _ in range(2):
                rows.append({"DOC": 0.75 if a < 0 else 1.5, "feed": 0.25 if b < 0 else 0.5, "material": 1 if c < 0 else 2,
                             "life": float(np.exp(3 - 0.3 * a - 0.1 * b - 0.7 * c + 0.05 * a * b + 0.02 * rng.standard_normal()))})
        f = M.factorial(pd.DataFrame(rows))
        want = {"I": 3, "A": -0.3, "B": -0.1, "C": -0.7, "AB": 0.05}
        for t, v in want.items():
            assert abs(f["beta"][f["terms"].index(t)] - v) < 0.03
        assert f["dof"] == 8

    def test_milling_data_and_taylor(self):
        df = load_milling()
        L = M.lives(df, 0.45)
        assert L.life.isna().sum() == 1 and int(L.loc[L.life.isna(), "case"].iloc[0]) == 6
        t = M.taylor(L)
        assert 0 < t["material_ratio"] < 0.5           # code 2 wears several times faster (steel vs cast iron)
        f = M.factorial(L)
        assert f["dof"] == 7 and f["p"][f["terms"].index("C")] < 0.001
        # Taylor exponents agree with the coded factorial main effects (b = −2β_A / ln 2)
        assert abs(t["b"] - (-2 * f["beta"][1] / np.log(2))) < 0.15

    def test_renewal_count_matches_theory(self):
        rng = np.random.default_rng(4)
        med, sig = 10.0, 0.25
        u = M.tools_used(np.full(40, 100.0), med, sig, 400, rng)
        mean_life = med * np.exp(sig ** 2 / 2)
        rate = u[:, 5:].mean()                          # renewal theorem: tools per period → minutes / mean life
        assert abs(rate - 100 / mean_life) < 0.15


class SiteJSON(unittest.TestCase):
    def test_site_json_is_complete(self):
        p = ROOT / "site/data/operations-7b.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        assert {"p010", "p060", "p066"} <= set(d)
        v = d["p010"]["verify"]
        assert v["exact"] == v["pairs"] and v["pairs"] > 100
        assert d["p010"]["totals"] == {"chains": 38, "stages": 15872, "arcs": 43589}
        assert d["p010"]["summary"]["lp_gap_max"] < 0.03
        assert d["p060"]["dp_check"]["max_abs_diff"] < 1e-9
        assert set(d["p066"]["criteria"]) == {"0.3", "0.45"}


if __name__ == "__main__":
    unittest.main()
