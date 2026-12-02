#!/usr/bin/env python3
"""Gate tests of the trunk replay (trunk.py).

The tests of the first group start no process: the base a commit is taken
as written against (on a made-up dependence relation), the trunk's
bookkeeping and the queue's bisection (with a gate and a ground truth that are
scripted), the continuation of a stopped run, the row fields, and the table's
verdict lines on hand-written rows.

The slow group (TRUNK_SLOW=1) runs the real commands: a 20-commit history at
N=100 through every arm, its continuation, and the first pairs of the frozen
pair set. It needs $BMB (or target/release/bmb), cargo, z3 and git.

  python3 bench/trunk/test_trunk.py
  TRUNK_SLOW=1 python3 bench/trunk/test_trunk.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trunk  # noqa: E402
from trunk import history  # noqa: E402

SLOW = os.environ.get("TRUNK_SLOW") == "1"
ROW_FIELDS = {"arm", "k", "window", "base", "stale", "behind", "status", "cost", "cpu", "wall"}
JUDGED_FIELDS = {"merge", "truth", "truth_merge"}  # on every row but `initial` and `orphaned`


def gen_history(d, commits=16, profile="contract-heavy", defs=400):
    """A small history file, made in this process."""
    path = os.path.join(d, f"{profile}-{defs}-{commits}.jsonl")
    with contextlib.redirect_stdout(io.StringIO()):
        history.main(["gen", path, "--defs", str(defs), "--commits", str(commits), "--profile", profile])
    return path


def trees(path):
    """(commits, [the tree after each commit, from 0])."""
    import copy
    header, commits = history.load(path)
    return commits, [copy.deepcopy(t) for _, t, _ in history.replay(header, commits)]


class FakeGround:
    """A ground truth that is scripted: every tree proves; the truth check
    fails on the trees whose digest is in `bad`."""

    def __init__(self, bad=()):
        self.bad = set(bad)

    def proves(self, tree):
        return True

    def truth(self, lang, tree, good=None):
        return tree.digest() not in self.bad


class FakeCtx:
    def __init__(self, d, window, ground=None):
        self.work = self.cell_dir = d
        self.window, self.ground = window, ground or FakeGround()
        self.variant, self.f_gate, self.rows = "world", "build", []

    def emit(self, rows):
        self.rows += [json.loads(json.dumps(r)) for r in rows]


class FakeWs:
    """A Rust workspace whose gate is scripted: a candidate fails when its
    texts are in `bad` (a list of unit-text dictionaries)."""

    def __init__(self, bad):
        self.bad, self.gated, self.state = bad, 0, []

    def gate(self, texts, cost):
        self.gated += 1
        ok = not any(texts == b for b in self.bad)
        self.state.append("gate-ok" if ok else "gate-failed")
        return ok, None if ok else "tests-failed", 3

    def accept(self):
        self.state.append("accept")

    def revert(self):
        self.state.append("revert")


def whole_file_merge(base, ours, theirs, work, cost):
    """A stand-in for `git merge-file` that starts no process: a unit both
    sides changed is a conflict."""
    merged, conflicts = {}, 0
    for u in base:
        if ours[u] == base[u] or ours[u] == theirs[u]:
            merged[u] = theirs[u]
        elif theirs[u] == base[u]:
            merged[u] = ours[u]
        else:
            merged[u], conflicts = ours[u], conflicts + 1
    return merged, conflicts


class Window(unittest.TestCase):
    def test_no_dependence(self):
        asked = []

        def ok(k, b):
            asked.append((k, b))
            return True
        self.assertEqual(trunk.base_index(10, 4, ok), 5)
        self.assertEqual(asked, [(10, 5)])

    def test_start_of_history(self):
        self.assertEqual(trunk.base_index(1, 16, lambda k, b: True), 0)
        self.assertEqual(trunk.base_index(3, 16, lambda k, b: True), 0)

    def test_walks_to_the_commit_depended_on(self):
        deps = {10: {7}, 11: {10}, 12: set(), 13: {3, 12}}

        def ok(k, b):  # commit k alone fits the head after b when all it depends on is there
            return all(d <= b for d in deps[k])
        self.assertEqual(trunk.base_index(10, 4, ok), 7)   # W' = 2
        self.assertEqual(trunk.base_index(11, 4, ok), 10)  # W' = 0: the head itself
        self.assertEqual(trunk.base_index(12, 4, ok), 7)   # W' = 4
        self.assertEqual(trunk.base_index(13, 4, ok), 12)
        self.assertEqual(trunk.base_index(10, 1, ok), 8)   # the window does not reach the dependence

    def test_head_is_not_asked(self):
        self.assertEqual(trunk.base_index(9, 2, lambda k, b: self.assertLess(b, k - 1)), 8)


class Bookkeeping(unittest.TestCase):
    """The trunk's state and rows, with a scripted ground truth and gate."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = gen_history(cls.tmp.name)
        cls.commits, cls.seq = trees(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.merge = trunk.text_merge
        trunk.text_merge = whole_file_merge

    def tearDown(self):
        trunk.text_merge = self.merge

    def edits(self, k):
        return self.commits[k - 1]["edits"]

    def arm(self, window, batch, bad_gate=(), ground=None):
        ctx = FakeCtx(self.tmp.name, window, ground)
        arm = trunk.RustArm(ctx, "Q", batch)
        arm.start(self.seq[0])
        arm.ws, arm.tip, arm.live = FakeWs(list(bad_gate)), arm.head, True
        return ctx, arm

    def test_apply_and_written(self):
        t, err = trunk.apply(self.seq[0], self.edits(1))
        self.assertIsNone(err)
        self.assertEqual(t.digest(), self.seq[1].digest())
        self.assertEqual(self.seq[0].digest(), trees(self.path)[1][0].digest(), "apply changed its argument")
        self.assertTrue(trunk.written(self.seq[0], self.seq[1]))
        self.assertFalse(trunk.written(self.seq[1], self.seq[1]))
        self.assertEqual(trunk.overlap(self.seq[0], self.seq[0], self.seq[1]), set())
        self.assertEqual(trunk.overlap(self.seq[0], self.seq[1], self.seq[1]), trunk.written(self.seq[0], self.seq[1]))
        gone, err = trunk.apply(self.seq[0], [{"op": "body", "unit": 0, "def": "no_such_9", "set": {"c": 1}}])
        self.assertIsNone(gone)
        self.assertEqual(err, "KeyError")

    def test_effective_edits(self):
        """On the tree it was drawn on every edit of a commit changes
        something and the reduced edits give the same tree; on the tree that
        already has a one-edit commit, the commit changes nothing."""
        for k in range(1, len(self.seq)):
            eff = trunk.effective(self.seq[k - 1], self.edits(k))
            self.assertEqual(len(eff), len(self.edits(k)), k)
            self.assertEqual(trunk.apply(self.seq[k - 1], eff)[0].digest(), self.seq[k].digest(), k)
            if len(self.edits(k)) == 1:
                self.assertEqual(trunk.effective(self.seq[k], self.edits(k)), [], k)

    def test_reduced_edit_leaves_what_the_trunk_wrote(self):
        """An edit that sets two fields, one of them to what the base holds,
        wrote only the other: applied to a head that changed the first, it
        must not undo that."""
        u, (name, _, info) = next((u, d) for u, unit in enumerate(self.seq[0].units) for d in unit.defs
                                  if d[1] == "leaf" and d[2]["tmpl"] in ("shift", "clamp"))
        edit = {"op": "body", "unit": u, "def": name, "set": {"tmpl": info["tmpl"], "c": info["c"] + 1}}
        eff = trunk.effective(self.seq[0], [edit])
        self.assertEqual(eff, [{"op": "body", "unit": u, "def": name, "set": {"c": info["c"] + 1}}])
        self.assertEqual(trunk.effective(self.seq[0], [{**edit, "set": dict(info)}]), [])

    def test_sequential_replay_reaches_the_history(self):
        """Window 0 in effect (every base is the head): every commit enters
        and the trunk is the history's tree."""
        ctx, arm = self.arm(window=1, batch=1)
        for k in range(1, len(self.seq)):
            arm.offer(k, k - 1, self.edits(k))
        arm.close()
        self.assertEqual([r["status"] for r in ctx.rows], ["accepted"] * (len(self.seq) - 1))
        self.assertEqual(arm.head.digest(), self.seq[-1].digest())
        for r in ctx.rows:
            self.assertLessEqual(ROW_FIELDS | JUDGED_FIELDS | {"batch", "truth_bmb"}, set(r))
            self.assertEqual((r["stale"], r["behind"], r["truth"], r["batch"]), (0, 0, True, [r["k"], r["k"]]))

    def test_batch_bisects_to_the_failing_commit(self):
        """A batch of four on one base; the gate fails on every candidate
        that holds the third. It is sent back alone, and the candidate that
        failed once is not built again."""
        four, units = [], set()
        for c in self.commits:  # four commits that fit the initial tree alone, in different unit files
            us = {e["unit"] for e in c["edits"]}
            if trunk.apply(self.seq[0], c["edits"])[0] is not None and not us & units and len(four) < 4:
                four.append(c["edits"])
                units |= us
        self.assertEqual(len(four), 4, "the test history has no four independent commits")
        mark = four[2][0]["unit"]
        bad_text = trunk.apply(self.seq[0], four[2])[0].text[("rust", mark)]
        ctx, arm = self.arm(window=4, batch=4)

        def gate(texts, cost):  # fails on every candidate that holds the third commit
            arm.ws.gated += 1
            ok = texts[mark] != bad_text
            return ok, None if ok else "tests-failed", 3
        arm.ws.gate = gate
        for k in (1, 2, 3, 4):
            arm.offer(k, 0, four[k - 1])
        self.assertEqual({r["k"]: r["status"] for r in ctx.rows},
                         {1: "accepted", 2: "accepted", 3: "sent-back", 4: "accepted"})
        self.assertEqual(ctx.rows[2]["reason"], "tests-failed")
        self.assertTrue(all(r["batch"] == [1, 4] for r in ctx.rows))
        # whole batch (fails), {1,2} (passes), {3,4} is the failed candidate again (not built),
        # {3} (fails), {4} (passes)
        self.assertEqual(arm.ws.gated, 4)
        self.assertEqual(ctx.rows[-1]["gates"], 4)
        self.assertEqual([r["behind"] for r in ctx.rows], [0, 1, 2, 2])
        want = self.seq[0]
        for k in (1, 2, 4):
            want = trunk.apply(want, four[k - 1])[0]
        self.assertEqual(arm.head.digest(), want.digest())
        self.assertEqual(arm.snaps[3].digest(), arm.snaps[2].digest())

    def test_sent_back_commit_orphans_what_depends_on_it(self):
        """A ground truth under which nothing proves on a base that lacks a
        sent-back commit: the next commit is orphaned, with the reason."""
        class Ground(FakeGround):
            def proves(self, tree):
                return False
        ctx, arm = self.arm(window=1, batch=1, ground=Ground())
        arm.offer(1, 0, self.edits(1))
        self.assertEqual((ctx.rows[0]["status"], ctx.rows[0]["reason"]), ("orphaned", "does-not-prove"))
        self.assertEqual(arm.head.digest(), self.seq[0].digest())
        self.assertNotIn("truth", ctx.rows[0])

    def test_integration_failure_is_visible_in_the_row(self):
        bad = self.seq[1].digest()
        ctx, arm = self.arm(window=1, batch=1, ground=FakeGround([bad]))
        arm.offer(1, 0, self.edits(1))
        row = ctx.rows[0]
        self.assertEqual((row["status"], row["truth"]), ("accepted", False))
        self.assertEqual(trunk.tally(ctx.rows)["failures"], 1)
        self.assertEqual(arm.good.digest(), self.seq[0].digest(), "the oracle's reference must stay a passing tree")

    def test_restore_gives_the_same_trunk(self):
        ctx, arm = self.arm(window=2, batch=2)
        for k in range(1, 7):
            arm.offer(k, max(0, k - 3), self.edits(k))
        arm.close()
        again = trunk.RustArm(FakeCtx(self.tmp.name, 2), "Q", 2)
        again.start(self.seq[0])
        for r in ctx.rows:
            again.restore(r["k"], r, self.edits(r["k"]))
        self.assertEqual(again.head.digest(), arm.head.digest())
        self.assertEqual(again.entered, arm.entered)
        self.assertEqual({k: t.digest() for k, t in again.snaps.items()},
                         {k: t.digest() for k, t in arm.snaps.items()})


    def bmb_arm(self, cls, window, bad=()):
        """F or FQ with a scripted gate: a candidate fails when its digest is
        in `bad`. The workspace is written as by a run; no process starts."""
        ctx = FakeCtx(os.path.join(self.tmp.name, cls.__name__ + str(window)), window)
        arm = cls(ctx)
        arm.start(self.seq[0])
        os.makedirs(arm.dir, exist_ok=True)
        arm.setup(False, {})
        arm.live, gated = True, []

        def gate(tree, selected, cost):
            gated.append(tree.digest())
            ok = tree.digest() not in bad
            return ok, None if ok else "gate-failed", 0
        arm.gate = gate
        return ctx, arm, gated

    def test_fq_at_window_one_decides_as_f(self):
        """FQ with batches of one makes F's decisions, commit by commit, also
        with a commit the gate refuses and the commits it leaves orphaned."""
        bad = {trunk.apply(self.seq[2], self.edits(3))[0].digest()}
        rows = {}
        for cls in (trunk.FArm, trunk.FQArm):
            ctx, arm, _ = self.bmb_arm(cls, 1, bad)
            for k in range(1, len(self.seq)):
                arm.offer(k, max(0, k - 2), self.edits(k))
            arm.close()
            rows[cls] = [(r["k"], r["status"], r.get("reason"), r.get("how")) for r in ctx.rows]
        self.assertEqual(rows[trunk.FArm], rows[trunk.FQArm])
        self.assertIn((3, "sent-back", "gate-failed", None), rows[trunk.FArm])

    def test_fq_batch_bisects_to_the_failing_commit(self):
        """As Q's: four commits on one base, the gate fails on every candidate
        that holds the third; it is sent back alone, the failed candidate is
        not built again, and the batch's gates are on its last row."""
        four, units = [], set()
        for c in self.commits:
            us = {e["unit"] for e in c["edits"]}
            if trunk.apply(self.seq[0], c["edits"])[0] is not None and not us & units and len(four) < 4:
                four.append(c["edits"])
                units |= us
        self.assertEqual(len(four), 4, "the test history has no four independent commits")
        ctx, arm, gated = self.bmb_arm(trunk.FQArm, 4)
        mark = four[2]

        def holds_third(tree):
            return trunk.effective(tree, mark) == []
        base_gate = arm.gate

        def gate(tree, selected, cost):
            gated.append(tree.digest())
            ok = not holds_third(tree)
            return ok, None if ok else "gate-failed", 0
        arm.gate = gate
        for k in (1, 2, 3, 4):
            arm.offer(k, 0, four[k - 1])
        self.assertIsNot(base_gate, gate)
        self.assertEqual({r["k"]: r["status"] for r in ctx.rows},
                         {1: "accepted", 2: "accepted", 3: "sent-back", 4: "accepted"})
        self.assertEqual({r["k"]: r.get("how") for r in ctx.rows if r["status"] == "accepted"},
                         {1: "batch", 2: "batch", 4: "batch"})
        self.assertTrue(all(r["batch"] == [1, 4] for r in ctx.rows))
        self.assertEqual(len(gated), 4)
        self.assertEqual(ctx.rows[-1]["gates"], 4)
        want = self.seq[0]
        for k in (1, 2, 4):
            want = trunk.apply(want, four[k - 1])[0]
        self.assertEqual(arm.head.digest(), want.digest())


class Resume(unittest.TestCase):
    def test_cut_batch_is_dropped(self):
        rows = [{"arm": "T", "k": 1}, {"arm": "Q", "k": 1, "batch": [1, 2]}, {"arm": "Q", "k": 2, "batch": [1, 2]},
                {"arm": "T", "k": 2}, {"arm": "Q", "k": 3, "batch": [3, 4]}]
        self.assertEqual(trunk.complete(rows), rows[:4])

    def test_cut_line_and_other_measurement(self):
        head = {"header": True, "mode": "run", "history": "h.jsonl", "window": 2, "variant": "world",
                "f_gate": "build", "truth": "cache", "machine": {"history_sha": "x", "bmb_sha": "y"}}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.jsonl")
            with open(p, "w") as f:
                f.write(json.dumps(head) + "\n" + json.dumps({"arm": "T", "k": 0, "status": "initial"}) + "\n"
                        + '{"arm": "T", "k": 1, "sta')
            done = trunk.resume(p, head)
            self.assertEqual(sorted(done["T"]), [0])
            self.assertEqual(len(trunk.read_lines(p)), 2)
            with self.assertRaises(SystemExit):
                trunk.resume(p, {**head, "window": 4})
            with self.assertRaises(SystemExit):
                trunk.resume(p, {**head, "machine": {"history_sha": "x", "bmb_sha": "other"}})


def row(arm, k, status, cpu=1.0, **more):
    return {"arm": arm, "k": k, "window": 2, "status": status, "cpu": cpu, "wall": cpu, "cost": {}, **more}


class Table(unittest.TestCase):
    def test_tally(self):
        rows = [row("T", 0, "initial", 9.0),
                row("T", 1, "accepted", how="independent", truth=True, truth_merge=True),
                row("T", 2, "accepted", how="reproved", truth=False, truth_merge=False),
                row("T", 3, "sent-back", reason="reproof-failed", truth=True, truth_merge=True),
                row("T", 4, "sent-back", reason="write-overlap", truth=True, truth_merge=None),
                row("T", 5, "orphaned", 0.0, reason="does-not-prove"),
                row("T", 6, "skipped", reason="merge-not-a-plan", truth=True, truth_merge=True)]
        t = trunk.tally(rows)
        self.assertEqual((t["commits"], trunk.offered(t), t["accepted"], t["sent_back"]), (6, 4, 2, 2))
        self.assertEqual((t["false_sent_back"], t["failures"], t["orphaned"], t["skipped"]), (1, 1, 1, 1))
        self.assertEqual((t["independent"], t["cpu"], t["initial_cpu"]), (1, 5.0, 9.0))
        g = trunk.tally([row("G", 1, "sent-back", reason="text-conflict", truth_merge=True),
                         row("G", 2, "sent-back", reason="text-conflict", truth_merge=False),
                         row("G", 3, "sent-back", reason="tests-failed", truth_merge=True)])
        self.assertEqual((g["text_conflicts"], g["false_text_conflicts"], g["false_sent_back"]), (2, 1, 2))

    def test_band(self):
        self.assertEqual(trunk.band(0.89), "T cheaper")
        self.assertEqual(trunk.band(1.11), "T dearer")
        for r in (0.9, 1.0, 1.1):
            self.assertIn("cannot be judged", trunk.band(r))

    def cell(self, **cpu):
        def t(c, sent=0, fail=0, false=0):
            return {**trunk.tally([]), "cpu": c, "sent_back": sent, "failures": fail, "false_sent_back": false}
        return {a: t(*v) if isinstance(v, tuple) else t(v) for a, v in cpu.items()}

    def test_gate_line_needs_a_majority(self):
        cells = {("h", 1): self.cell(T=5.0, F=9.0), ("h", 2): self.cell(T=9.0, F=9.0), ("h", 4): self.cell(T=1.0, F=2.0)}
        lines = trunk.line_gate(cells)
        self.assertIn("1 of 3 cells refuted - not refuted", lines[0])
        cells[("h", 4)] = self.cell(T=3.0, F=2.0)
        self.assertIn("2 of 3 cells refuted - REFUTED", trunk.line_gate(cells)[0])
        cells[("h", 8)] = self.cell(T=1.0, F=2.0)
        self.assertIn("2 of 4 cells refuted - not refuted", trunk.line_gate(cells)[0], "half is not a majority")

    def test_rust_line_takes_the_cheaper_arm_and_the_band(self):
        cells = {("h", 2): self.cell(T=10.0, G=30.0, Q=10.5), ("h", 4): self.cell(T=(5.0, 0, 1), G=20.0)}
        lines = trunk.line_rust(cells)
        self.assertIn("C_T/C_Q = 0.952: cannot be judged", lines[1])
        self.assertIn("C_T/C_G = 0.250: T cheaper", lines[2])
        self.assertIn("T <= Rust FAILS", lines[2])
        self.assertEqual(trunk.rust_arm(self.cell(T=1.0, F=1.0)), None)

    def test_failure_line(self):
        ok = {("h", 2): self.cell(T=1.0)}
        self.assertIn("not refuted", trunk.line_failures(ok, None))
        self.assertIn("REFUTED", trunk.line_failures({("h", 2): self.cell(T=(1.0, 0, 1))}, None))
        pair = {"T": {**trunk.tally([]), "failures": 1, "failing": 58}}
        line = trunk.line_failures(ok, pair)
        self.assertIn("1 of 58 pairs", line)
        self.assertIn("REFUTED", line)
        self.assertIn("no rows of arm T", trunk.line_failures({("h", 2): self.cell(G=1.0)}, None))

    def test_send_back_and_model_lines(self):
        same = {("h", 2): self.cell(T=(1.0, 2, 0), G=(1.0, 2, 0))}
        self.assertIn("not opened", trunk.line_model(same))
        apart = {("h", 2): self.cell(T=(1.0, 2, 0), G=(1.0, 3, 0))}
        self.assertIn("to be opened", trunk.line_model(apart))
        t = {**trunk.tally([]), "sent_back": 4, "false_sent_back": 2}
        g = {**trunk.tally([]), "text_conflicts": 10, "false_text_conflicts": 4}
        self.assertIn("T is at a disadvantage", trunk.line_send_backs({("h", 2): {"T": t, "G": g}}))
        g["false_text_conflicts"] = 5
        self.assertIn("no disadvantage", trunk.line_send_backs({("h", 2): {"T": t, "G": g}}))

    def test_table_from_files(self):
        head = {"header": True, "bench": "trunk", "mode": "run", "history": "body-heavy-1k.jsonl", "window": 2,
                "variant": "world", "f_gate": "build", "truth": "cache", "upto": None, "defs": 1000,
                "machine": {"harness": "frozen", "dirty": False}}
        rows = [row("T", 1, "accepted", 2.0, how="independent", truth=True, truth_merge=True, proof_cpu=1.5),
                row("F", 1, "accepted", 4.0, how="gate", truth=True, truth_merge=True),
                row("G", 1, "sent-back", 8.0, reason="text-conflict", truth=True, truth_merge=True)]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.jsonl")
            with open(p, "w") as f:
                f.write("".join(json.dumps(x) + "\n" for x in [head] + rows))
            text = trunk.table([p])
            self.assertIn("Verdict lines (registered cells):", text)
            self.assertIn("| body-heavy-1k.jsonl | 1000 | 2 | T | 1 | 1 | 1 | 0 (0) | 0 | 0 | 0 | 2.0s | 1.5s | 0.0s | 1 (1.000) |",
                          text)
            # The registered comparison takes T's charged cost (with the build); the proof alone is shown beside it.
            self.assertIn("C_T 2.0s (proof only 1.5s), C_F 4.0s", text)
            self.assertIn("C_T/C_G = 0.250", text)
            self.assertIn("to be opened", text)
            with open(p, "a") as f:
                f.write(json.dumps(rows[0]) + "\n")
            with self.assertRaises(SystemExit):
                trunk.table([p])
        self.assertFalse(trunk.is_registered({**head, "upto": 20}))
        self.assertFalse(trunk.is_registered({**head, "history": "other.jsonl"}))


class Pairs(unittest.TestCase):
    def test_frozen_set_is_the_recorded_one(self):
        """The copied generator still gives the frozen bytes (no process)."""
        header, pairs, got = trunk.semantic.frozen()
        self.assertEqual(got, trunk.semantic.recorded_sha())
        self.assertEqual((len(pairs), len(header["families"])), (192, 12))
        bg = trunk.semantic.background(header["defs"])
        base, a, b, m = trunk.semantic.trees(bg, pairs[0])
        self.assertNotEqual(trunk.pair_texts(a), trunk.pair_texts(base))


@unittest.skipUnless(SLOW, "runs bmb, cargo and git: set TRUNK_SLOW=1")
class Slow(unittest.TestCase):
    """SLOW: the real commands on a 20-commit history at N=100."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = os.path.join(cls.tmp.name, "work")
        cls.hist = gen_history(cls.tmp.name, 20, "contract-heavy", 100)
        cls.out = os.path.join(cls.tmp.name, "r.jsonl")
        trunk.main(["run", cls.hist, "--work", cls.work, "--out", cls.out, "--window", "2",
                    "--arms", "t,f,fq,g,q"])
        cls.heads, cls.rows = trunk.read_rows(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_arm_has_every_commit(self):
        for arm in ("T", "F", "FQ", "G", "Q"):
            rows = [r for r in self.rows if r["arm"] == arm]
            self.assertEqual([r["k"] for r in rows], list(range(21)), arm)
            self.assertEqual(rows[0]["status"], "initial")
            for r in rows[1:]:
                self.assertIn(r["status"], ("accepted", "sent-back", "orphaned", "skipped"), r)
                self.assertLessEqual(ROW_FIELDS, set(r), r)
                if r["status"] != "orphaned":
                    self.assertLessEqual(JUDGED_FIELDS, set(r), r)
                self.assertLessEqual(r["stale"], 2)
                self.assertGreaterEqual(r["cpu"], 0.0)

    def test_bmb_arms_let_nothing_failing_in(self):
        for arm in ("T", "F", "FQ"):
            self.assertEqual(trunk.tally([r for r in self.rows if r["arm"] == arm])["failures"], 0, arm)

    def test_t_spends_on_queries_only_where_it_must(self):
        t = [r for r in self.rows if r["arm"] == "T" and r["status"] == "accepted"]
        self.assertTrue(t)
        for r in t:
            self.assertIn(r["how"], ("independent", "reproved"))
            self.assertIn("reads", r["cost"])
            self.assertEqual(r["cost"]["reads"][0], 3)

    def test_t_builds_what_it_accepts_through_the_cache(self):
        """Every accepted commit of T is built and charged; the proofs come
        from the cache (the charged proof of the commit alone and T's re-proofs)."""
        for r in self.rows:
            if r["arm"] != "T" or r["status"] == "initial":
                continue
            self.assertIn("proof_cpu", r if r["status"] != "orphaned" else {"proof_cpu": 0}, r)
            if r["status"] == "accepted":
                self.assertIs(r["built"], True, r)
                self.assertEqual(r["cost"]["build"][0], 1, r)
                # A definition can be encoded again (the cache keeps one
                # entry per definition, and the seed proof of an older
                # neighbour replaced it), but no obligation is asked anew.
                self.assertEqual(r["proof_misses"], 0, r)
                self.assertAlmostEqual(r["cpu"], r["proof_cpu"] + r["cost"]["build"][1], places=3)
                # The proof of the commit alone is charged, and shown apart.
                self.assertEqual(r["cost"]["seed"], r["seed"]["seed"], r)
            elif r["status"] == "sent-back":
                self.assertNotIn("build", r["cost"], r)

    def test_oracle_never_fails_what_is_proved(self):
        """The oracle checks the contracts the proof establishes: a tree the
        oracle fails and BMB proves would be a defect of one of the two."""
        for r in self.rows:
            if r["arm"] in "GQ" and r.get("truth") is False:
                self.assertIs(r["truth_bmb"], False, r)

    def test_table_and_continuation(self):
        text = trunk.table([self.out])
        self.assertIn("NOT the registered ones", text)
        self.assertIn("| FQ |", text)
        self.assertIn("3. ADR-0154 comparison (the cheapest of T, F, FQ", text)
        self.assertIn("3a. As first registered and superseded", text)
        trunk.main(["run", self.hist, "--work", self.work, "--out", self.out, "--window", "2",
                    "--arms", "t,f,fq,g,q"])
        heads, rows = trunk.read_rows(self.out)
        self.assertEqual(len(heads), 2)
        self.assertEqual(rows, self.rows, "a complete run measured again")
        self.assertEqual(heads[1]["from"], {a: 21 for a in ("T", "F", "FQ", "G", "Q")})

    def test_pairs(self):
        out = os.path.join(self.tmp.name, "p.jsonl")
        trunk.main(["pairs", "--work", self.work, "--out", out, "--limit", "8"])
        _, rows = trunk.read_rows(out)
        self.assertEqual(sorted((r["k"], r["arm"]) for r in rows), sorted((k, a) for k in range(8) for a in "GT"))
        for r in rows:
            if r["arm"] == "T" and r["status"] == "accepted":
                self.assertIs(r["truth"], True, r)


if __name__ == "__main__":
    unittest.main()
