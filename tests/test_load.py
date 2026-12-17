import json
import unittest
from load_report import compare
from evaluate import grade


class Drift(unittest.TestCase):
    def row(self, obj, **options):
        expected = {"ticket": "A", "action": "hold", "add": 0}
        raw = json.dumps({**expected, **obj}, **options)
        return dict(ticket="A", truth="hold", raw=raw, **grade(raw, expected))

    def test_cosmetic(self):
        diff = compare(self.row({}), self.row({}, sort_keys=True))
        self.assertTrue(diff["raw_change"])
        self.assertFalse(diff["object_change"])
        self.assertFalse(diff["lost"])

    def test_operational(self):
        diff = compare(self.row({}), self.row({"add": 2}))
        self.assertFalse(diff["action_change"])
        self.assertTrue(diff["object_change"])
        self.assertTrue(diff["lost"])

    def test_invalid_is_separate(self):
        diff = compare(self.row({}), self.row({"add": True}))
        self.assertTrue(diff["invalid_pair"])
        self.assertFalse(diff["object_change"])
        self.assertTrue(diff["lost"])
