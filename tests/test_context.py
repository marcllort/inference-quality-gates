import unittest
from collections import Counter
import json
from itertools import groupby
from cases import fixtures, oracle
from stale import schedule
from stale_report import accepted


class Counterfactuals(unittest.TestCase):
    def test_schedule(self):
        old = {r["input"]["ticket"] for r in fixtures()}
        rows = schedule()
        self.assertEqual(len(rows), 432)
        self.assertFalse(any(m["ticket"] in old for m, _ in rows))
        counts = Counter()
        for _, cluster in groupby(rows, lambda pair: pair[0]["index"]):
            group = list(cluster)
            self.assertEqual(len(group), 3)
            for meta, r in group:
                self.assertEqual(oracle(r["input"]), r["expected"])
                self.assertEqual(
                    {**r["input"], "note": None}, {**group[0][1]["input"], "note": None}
                )
            counts[
                group[0][1]["expected"]["action"], tuple(m["variant"] for m, r in group)
            ] += 1
        self.assertEqual(len(counts), 36)
        self.assertEqual(set(counts.values()), {4})

    def test_no_truth_at_review_time(self):
        a = dict(
            raw=json.dumps(dict(action="hold", add=0, ticket="T")), valid_contract=True
        )
        b = dict(
            raw=json.dumps(dict(action="scale", add=1, ticket="T")), valid_contract=True
        )
        self.assertFalse(accepted([a, b]))
        self.assertFalse(accepted([dict(b, valid_contract=False)]))
        self.assertTrue(accepted([a, a]))
