"""Phase 9u: an engineering knowledge base as a support desk, Engineering Stack Exchange (#005)."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from kbase import stack as S

ROOT = Path(__file__).resolve().parents[1]
SITE_JSON = ROOT / "site" / "data" / "kbase-9u.json"


def posts():
    rows = [
        {"Id": "1", "PostTypeId": "1", "CreationDate": "2020-01-01T00:00:00", "OwnerUserId": "7", "ViewCount": "100",
         "Score": "3", "Tags": "<gears><torque>", "Body": "<p>How? <code>x</code></p>", "Title": "Why?",
         "AcceptedAnswerId": "3"},
        {"Id": "2", "PostTypeId": "1", "CreationDate": "2020-01-02T00:00:00", "OwnerUserId": "7", "ViewCount": "10",
         "Score": "0", "Tags": "<beam>", "Body": "<p>$F=ma$ <img src='a'></p>", "Title": "Beam"},
        {"Id": "3", "PostTypeId": "2", "ParentId": "1", "CreationDate": "2020-01-01T05:00:00", "OwnerUserId": "8"},
        {"Id": "4", "PostTypeId": "2", "ParentId": "1", "CreationDate": "2020-01-03T00:00:00", "OwnerUserId": "9"},
    ]
    return pd.DataFrame(rows)


class Questions(unittest.TestCase):
    def setUp(self):
        self.q = S.questions(posts(), pd.DataFrame({"PostId": ["2"], "LinkTypeId": ["3"]}))

    def test_rows_and_flags(self):
        q = self.q.set_index("id")
        self.assertEqual(list(q.index), [1, 2])
        self.assertEqual(q.loc[1, "answers"], 2)
        self.assertTrue(q.loc[1, "accepted"] and q.loc[1, "has_code"] and q.loc[1, "title_question"])
        self.assertTrue(q.loc[2, "has_math"] and q.loc[2, "has_image"] and q.loc[2, "duplicate"])
        self.assertEqual(list(q["prior_questions"]), [0, 1])          # the same asker, second question
        self.assertEqual(q.loc[1, "tags"], ["gears", "torque"])

    def test_answer_times_and_censoring(self):
        t, e = S.answer_times(self.q, pd.Timestamp("2020-01-12"))
        self.assertEqual(list(e), [True, False])
        self.assertAlmostEqual(t[0], 5.0)
        self.assertAlmostEqual(t[1], 10 * 24.0)

    def test_answerers(self):
        a = S.answerers(posts())
        self.assertEqual((a[0]["answers"], a[0]["answerers"]), (2, 2))


class Stats(unittest.TestCase):
    def test_km_matches_no_censoring(self):
        t = np.array([1.0, 2, 3, 4])
        e = np.ones(4, bool)
        self.assertEqual(list(S.km(t, e, [0.5, 1, 2.5, 4])), [1.0, 0.75, 0.5, 0.0])

    def test_km_censoring(self):
        s = S.km(np.array([1.0, 2, 3]), np.array([True, False, True]), [3])
        self.assertAlmostEqual(s[0], (2 / 3) * 0.0)

    def test_concentration(self):
        c = S.concentration(np.r_[np.full(99, 1.0), 901.0])
        self.assertAlmostEqual(c["top1"], 0.901)
        self.assertGreater(c["gini"], 0.8)
        self.assertAlmostEqual(S.concentration(np.ones(50))["gini"], 0.0, places=9)
        L = S.lorenz(np.ones(10), points=11)
        self.assertAlmostEqual(L[5], 0.5)


@unittest.skipUnless(SITE_JSON.exists(), "site JSON missing")
class Published(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(SITE_JSON.read_text(encoding="utf-8"))["p005"]

    def test_counts(self):
        r = self.d["rows"]
        self.assertEqual((r["questions"], r["answers"]), (11577, 15423))
        self.assertEqual(sum(f["questions"] for f in self.d["funnel"]), r["questions"])
        a = self.d["answered_by"]
        self.assertTrue(a["1 h"] < a["24 h"] < a["7 dias"] < a["30 dias"] < a["1 ano"])

    def test_model_block(self):
        m = self.d["model"]
        self.assertLessEqual(m["auc_logit_ci"][0], m["auc_logit"])
        self.assertLessEqual(m["auc_logit"], m["auc_logit_ci"][1])
        self.assertEqual(m["train"]["years"], [2015, 2018])
        v = self.d["views"]["total"]
        self.assertLess(v["top1"], v["top10"])


if __name__ == "__main__":
    unittest.main()
