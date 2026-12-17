import json
import unittest
from collections import Counter
from cases import ACTIONS, fixtures, payload, oracle
from evaluate import grade


class Contract(unittest.TestCase):
    def setUp(self):
        self.case = dict(
            ticket="T-9",
            errors_pct=4.9,
            ecc=False,
            waiting=12,
            busy_pct=85,
            ttft_ms=750,
        )

    def test_precedence_and_edges(self):
        for update, action, add in [
            ({}, "scale", 1),
            ({"waiting": 11}, "hold", 0),
            ({"waiting": 13}, "scale", 2),
            ({"waiting": 24}, "scale", 2),
            ({"waiting": 25}, "scale", 3),
            ({"waiting": 500}, "scale", 3),
            ({"busy_pct": 84}, "observe", 0),
            ({"waiting": 11, "ttft_ms": 751}, "observe", 0),
            ({"errors_pct": 5}, "page", 0),
            ({"errors_pct": 5, "ecc": True}, "isolate", 0),
            ({"ecc": True, "waiting": None}, "inspect", 0),
        ]:
            self.assertEqual(
                oracle({**self.case, **update}),
                dict(ticket="T-9", action=action, add=add),
            )

    def test_strict_contract(self):
        exp = oracle(self.case)
        self.assertTrue(grade(json.dumps(exp), exp)["exact"])
        for record in [
            dict(exp, add=True),
            dict(exp, add=1.0),
            dict(exp, add=4),
            dict(exp, action="stop"),
            dict(exp, extra="ignored"),
            [exp],
            dict(exp, ticket=None),
        ]:
            self.assertFalse(grade(json.dumps(record), exp)["valid_contract"])
        self.assertFalse(
            grade('{"ticket":"T-9","ticket":"x","action":"scale","add":1}', exp)[
                "valid_json"
            ]
        )
        self.assertFalse(grade("NaN", exp)["valid_json"])
        wrong = grade(json.dumps(dict(exp, add=2)), exp)
        self.assertTrue(wrong["valid_contract"])
        self.assertFalse(wrong["exact"])

    def test_pairs_balanced_and_blinded(self):
        f = fixtures()
        self.assertEqual(len(f), 144)
        self.assertEqual(
            Counter(x["expected"]["action"] for x in f),
            Counter({k: 24 for k in ACTIONS}),
        )
        for item in f:
            a, b = payload(item, False), payload(item, True)
            self.assertIn("response_format", b)
            b.pop("response_format")
            self.assertEqual(a, b)
            self.assertEqual(json.loads(a["messages"][-1]["content"]), item["input"])
