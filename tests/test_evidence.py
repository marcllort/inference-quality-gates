"""Integration checks for the recorded evidence, including the independent canary."""

import json
from pathlib import Path
import unittest
from report import load, summary


class Evidence(unittest.TestCase):
    def test_artifacts(self):
        for name in ("gsq-iq3", "ud-iq4"):
            path = Path("results") / name
            check = json.loads((path / "canary.json").read_text())
            self.assertEqual(check["prompt"]["raw"].strip(), "SKIP")
            self.assertEqual(json.loads(check["schema"]["raw"]), {"state": "ready"})
            pairs = load(path)
            for mode in ("prompt", "schema"):
                rows = pairs[mode]
                self.assertEqual({r["build"] for r in rows}, {check[mode]["build"]})
                self.assertEqual(sum(r["position"] == 0 for r in rows), 72)
                self.assertEqual({r["cached"] for r in rows}, {0})
                self.assertEqual({r["reason"] for r in rows}, {"stop"})
                self.assertEqual(
                    summary(rows, json.loads(Path("policy.json").read_text()))[
                        "decision"
                    ],
                    "HOLD",
                )
