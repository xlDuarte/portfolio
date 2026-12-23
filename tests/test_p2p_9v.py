"""Phase 9v: purchase-to-pay process from the BPI Challenge 2019 event log (#006)."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from p2p import log as L
from p2p import process as P

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "p2p-9v.json"
T = pd.Timestamp

XES = """<?xml version="1.0"?><log xmlns="http://www.xes-standard.org/"><string key="concept:name" value="x"/>
<trace><string key="concept:name" value="1_1"/><string key="Purchasing Document" value="1"/><string key="Vendor" value="v"/>
<event><string key="concept:name" value="Create Purchase Order Item"/><string key="org:resource" value="user_1"/>
<date key="time:timestamp" value="2018-01-02T10:00:00.000Z"/><float key="Cumulative net worth (EUR)" value="50.0"/></event>
<event><string key="concept:name" value="Record Goods Receipt"/><string key="org:resource" value="user_1"/>
<date key="time:timestamp" value="2018-01-05T10:00:00.000Z"/><float key="Cumulative net worth (EUR)" value="50.0"/></event></trace>
<trace><string key="concept:name" value="1_2"/><string key="Purchasing Document" value="1"/><string key="Vendor" value="v"/>
<event><string key="concept:name" value="Create Purchase Order Item"/><string key="org:resource" value="batch_1"/>
<date key="time:timestamp" value="2018-01-02T10:00:00.000Z"/><float key="Cumulative net worth (EUR)" value="7.0"/></event></trace></log>"""


def items(n=1, **kw):
    d = pd.DataFrame({"created": [T("2018-01-10 12:00")] * n, "vendor": ["v"] * n})
    for k in ("received", "invoiced", "vendor_invoice", "paid", "deleted"):
        d[k] = pd.NaT
    d["creator"], d["receiver"] = "user_1", "user_2"
    return d.assign(**kw)


class Log(unittest.TestCase):
    def test_read_and_milestones(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.xes"
            f.write_text(XES, encoding="utf-8")
            c, e = L.read_xes(f)
        self.assertEqual((len(c), len(e), c["po"].nunique()), (2, 3, 1))
        d = P.milestones(c, e)
        self.assertEqual(d.loc[0, "received"], T("2018-01-05 10:00"))
        self.assertTrue(pd.isna(d.loc[1, "received"]))
        self.assertEqual(list(d["value"]), [50.0, 7.0])
        self.assertEqual(int(P.variants(e).sum()), 2)


class Process(unittest.TestCase):
    def test_durations_censor_at_deletion_and_extraction(self):
        d = items(3, received=[T("2018-01-12 12:00"), pd.NaT, pd.NaT], deleted=[pd.NaT, T("2018-01-15 12:00"), pd.NaT])
        t, e = P.durations(d, "received", T("2018-01-20 12:00"))
        self.assertEqual(list(t), [2.0, 5.0, 10.0])
        self.assertEqual(list(e), [True, False, False])

    def test_km(self):
        t, e = np.array([1.0, 2, 3, 4]), np.array([True, False, True, True])
        np.testing.assert_allclose(P.km(t, e, [0, 1, 3, 4]), [1, .75, .375, 0])
        self.assertEqual(P.km_quantile(t, e, .5), 3.0)
        self.assertTrue(np.isnan(P.km_quantile(t, np.array([True, False, False, False]), .5)))

    def test_compliance(self):
        d = items(4, vendor_invoice=[T("2018-01-08 22:59"), T("2018-01-09 22:59"), pd.NaT, pd.NaT],
                  paid=[pd.NaT, pd.NaT, T("2018-02-01"), T("2018-02-01")],
                  received=[pd.NaT, pd.NaT, T("2018-02-03"), pd.NaT], receiver=["user_1", "user_2", "batch_1", "user_2"],
                  creator=["user_1", "user_1", "batch_1", "user_1"])
        b = {k: list(v) for k, v in P.compliance(d).items()}
        self.assertEqual(b["invoice_before_order"], [True, False, False, False])   # one day of slack
        self.assertEqual(b["paid_before_receipt"], [False, False, True, False])
        self.assertEqual(b["paid_without_receipt"], [False, False, False, True])
        self.assertEqual(b["same_person"], [True, False, False, False])            # batch users do not count


class Models(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(0)

    def test_fixed_effects_match_dummies(self):
        n = 400
        a, b = self.rng.integers(0, 12, n), self.rng.integers(0, 5, n)
        x = self.rng.normal(size=n) + a
        y = 2 * x + 3 * a - b + self.rng.normal(size=n)
        D = np.column_stack([x, np.eye(12)[a], np.eye(5)[b][:, 1:]])
        coef, se = P.fe_ols(y, x[:, None], [a, b], a)
        self.assertAlmostEqual(coef[0], np.linalg.lstsq(D, y, rcond=None)[0][0], places=6)
        self.assertGreater(se[0], 0)

    def test_icc(self):
        g = np.repeat(np.arange(300), 10)
        y = self.rng.normal(size=300)[g] * np.sqrt(3) + self.rng.normal(size=3000)
        self.assertAlmostEqual(P.icc(y, g), .75, delta=.05)
        self.assertLess(P.icc(self.rng.normal(size=3000), g), .05)

    def test_auc_weights_and_ties(self):
        y, s = np.array([0, 0, 1, 1]), np.array([.1, .5, .5, .9])
        self.assertAlmostEqual(P.auc(y, s), .875)
        w = np.array([1, 2, 1, 3])
        self.assertAlmostEqual(P.auc(y, s, w), P.auc(np.repeat(y, w), np.repeat(s, w)))

    def test_history_has_no_look_ahead(self):
        n = 300
        d = items(n)
        d["created"] = T("2018-01-01") + pd.to_timedelta(np.sort(self.rng.uniform(0, 200, n)), unit="D")
        d["vendor"] = self.rng.choice(["a", "b", "c"], n)
        d["received"] = d["created"] + pd.to_timedelta(self.rng.exponential(25, n), unit="D")
        h = P.history(d, 30)
        wait = pd.Timedelta(days=30)
        for i in range(n):
            known = d[d["created"] + wait < d.loc[i, "created"]]
            own = known[known["vendor"] == d.loc[i, "vendor"]]
            self.assertEqual(h.loc[i, "vendor_n"], len(own))
            if len(known):
                late = lambda q: ((q["received"] - q["created"]) > wait).sum()  # noqa: E731
                self.assertAlmostEqual(h.loc[i, "vendor_late"], (late(own) + 20 * late(known) / len(known)) / (len(own) + 20))
        cut = d.loc[200, "created"]                    # changing the future must not change the past
        e = d.copy()
        e.loc[e["received"] >= cut, "received"] = cut + pd.Timedelta(days=400)
        pd.testing.assert_frame_equal(P.history(e, 30).loc[:200, ["vendor_n", "vendor_log_days"]], h.loc[:200, ["vendor_n", "vendor_log_days"]])


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p006"]

    def test_counts_match_the_publisher(self):
        want = json.loads((ROOT / "data/bpi2019/manifest.json").read_text(encoding="utf-8"))["expected"]
        r = self.d["rows"]
        self.assertEqual((r["log_items"], r["log_events"], r["log_documents"]),
                         (want["items"], want["events"], want["purchase_documents"]))

    def test_curves_and_models(self):
        c, t = self.d["curves"], self.d["times"]
        for k in ("received", "invoiced", "paid"):
            self.assertTrue(np.all(np.diff(c[k]) >= 0))
        self.assertTrue(t["received"]["median"] < t["invoiced"]["median"] < t["paid"]["median"])
        for m in self.d["late"]["models"].values():
            self.assertTrue(m["auc_ci"][0] < m["auc"] < m["auc_ci"][1])
            self.assertLess(m["brier"], self.d["late"]["brier_base"])


if __name__ == "__main__":
    unittest.main()
