#!/usr/bin/env python3
"""Gate of the task set `gate-d-h2` (the histories of `gate-d` with
complete statements): the set is what the generator writes, its MANIFEST
lists it, it has the eight histories of `gate-d`, and each task differs
from its `gate-d` task in the statements of its steps alone (the codes,
the set-up, the cases, the reference solutions and the weak solutions are
the same). Each step shows 1 to 8 examples, every one a line its own cases
print. The oracles and weak controls take hours (`pair.py check --tasks
bench/twin/gate-d-h2`); they are run when the set changes and recorded in
the set's README, not here."""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pair  # noqa: E402

SET = os.path.join(HERE, "gate-d-h2")
BASE = os.path.join(HERE, "gate-d")


def run(*argv):
    return subprocess.run([sys.executable, *argv], capture_output=True, text=True)


def examples(prompt):
    """The JSON rows a step's statement shows."""
    return [json.loads(x.strip()) for x in prompt.splitlines() if x.strip().startswith('{"code"')]


class Generated(unittest.TestCase):
    def test_the_tasks_are_generated(self):
        r = run(os.path.join(HERE, "port_replay.py"), "--set", "gate-d-h2", "check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_manifest_lists_the_set(self):
        r = run(os.path.join(HERE, "port_sets.py"), "manifest", "gate-d-h2", "--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Frozen(unittest.TestCase):
    def setUp(self):
        self.tasks = pair.load_tasks(SET)
        self.base = {t["id"]: t for t in pair.load_tasks(BASE) if t["family"] == "history"}

    def test_the_histories_of_gate_d(self):
        self.assertEqual(sorted(t["id"] for t in self.tasks), sorted(self.base))
        self.assertEqual(len(self.tasks), 8)
        self.assertEqual({t["family"] for t in self.tasks}, {"history"})

    def test_only_the_statements_differ(self):
        for t in self.tasks:
            b = self.base[t["id"]]
            self.assertEqual({k: v for k, v in t.items() if k != "steps"},
                             {k: v for k, v in b.items() if k != "steps"}, t["id"])
            self.assertEqual(len(t["steps"]), len(b["steps"]), t["id"])
            for st, sb in zip(t["steps"], b["steps"]):
                self.assertEqual({k: v for k, v in st.items() if k != "prompt"},
                                 {k: v for k, v in sb.items() if k != "prompt"}, t["id"])

    def test_each_step_shows_one_to_eight_examples_of_its_code(self):
        for t in self.tasks:
            for st in t["steps"]:
                rows = examples(st["prompt"])
                self.assertTrue(1 <= len(rows) <= 8, (t["id"], st["source"]["code"], len(rows)))
                self.assertEqual({r["code"] for r in rows}, {st["source"]["code"]}, t["id"])
                files = {f.split("/", 2)[-1] for c in st["cases"] for f in c["files"]}
                for r in rows:
                    self.assertIn(r["file"], files, (t["id"], r))


if __name__ == "__main__":
    unittest.main()
