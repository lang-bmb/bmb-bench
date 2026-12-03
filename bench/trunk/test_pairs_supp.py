#!/usr/bin/env python3
"""Tests of pairs_supp.py that start no process (the gate and the proof are
replaced). `python3 bench/trunk/test_pairs_supp.py`."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pairs_supp  # noqa: E402
import trunk  # noqa: E402


class Frozen(unittest.TestCase):
    def test_the_frozen_harness_is_untouched(self):
        self.assertEqual(trunk.harness_state(), "frozen")
        self.assertNotIn("pairs_supp.py", trunk.HARNESS)


class FRow(unittest.TestCase):
    def setUp(self):
        hdr, prs, _ = trunk.semantic.frozen()
        self.pair, self.bg = prs[0], trunk.semantic.background(hdr["defs"])
        self.calls, self.old = [], pairs_supp.gate

    def tearDown(self):
        pairs_supp.gate = self.old

    def fake(self, verdicts):
        def gate(path, cache, src, stats):
            self.calls.append((cache, os.path.basename(os.path.dirname(src))))
            return verdicts[len(self.calls) - 1], 3, [1, 0.5, 0.6]
        pairs_supp.gate = gate

    def test_the_merge_is_gated_after_a_through_one_cache(self):
        self.fake([True, True])
        with tempfile.TemporaryDirectory() as d:
            row = pairs_supp.f_row(self.pair, self.bg, d, True, "bmb", "C")
        self.assertEqual(self.calls, [("C", "fa"), ("C", "fm")])
        self.assertEqual((row["arm"], row["status"], row["how"], row["cpu"]), ("F", "accepted", "gate", 0.5))
        self.assertEqual(row["head_gate"], [1, 0.5, 0.6])  # A's gate: on the row, not in its cpu
        self.assertEqual((row["truth"], row["truth_merge"]), (True, True))

    def test_a_failing_gate_sends_back(self):
        self.fake([True, False])
        with tempfile.TemporaryDirectory() as d:
            row = pairs_supp.f_row(self.pair, self.bg, d, False, "bmb", "C")
        self.assertEqual((row["status"], row["reason"]), ("sent-back", "gate-failed"))
        self.assertEqual(trunk.tally([row])["failures"], 0)

    def test_an_accepted_failing_merge_is_an_integration_failure(self):
        self.fake([True, True])
        with tempfile.TemporaryDirectory() as d:
            row = pairs_supp.f_row(self.pair, self.bg, d, False, "bmb", "C")
        self.assertEqual(trunk.tally([row])["failures"], 1)


class Families(unittest.TestCase):
    def test_counts(self):
        head = {"header": True, "truth": "cold", "machine": {"lang_bmb_commit": "c" * 40, "bmb_sha": "b" * 64,
                                                             "history_sha": "h" * 64}}
        rows = [{"arm": "T", "k": 0, "family": "x", "status": "sent-back", "truth": False, "truth_merge": False},
                {"arm": "G", "k": 0, "family": "x", "status": "accepted", "truth": False, "truth_merge": False},
                {"arm": "T", "k": 1, "family": "y", "status": "accepted", "truth": True, "truth_merge": True},
                {"arm": "G", "k": 1, "family": "y", "status": "accepted", "truth": True, "truth_merge": True}]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p.jsonl")
            with open(p, "w") as f:
                f.write("".join(json.dumps(r) + "\n" for r in [head] + rows))
            text = pairs_supp.families([p])
        self.assertIn("| `x` | G | 1 | 1 | 0 | 1 | 1 |", text)
        self.assertIn("| **all** | T | 2 | 1 | 1 | 1 | 0 |", text)


if __name__ == "__main__":
    unittest.main()
