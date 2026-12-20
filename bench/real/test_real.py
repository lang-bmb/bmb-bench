#!/usr/bin/env python3
"""Gate tests of the real-history harness (bench/real/real.py).

The default group starts git and python only. The repository it replays is
a fixture made here in a temporary directory (a few commits with a
`selfhost/` and a `compiler/`): it tests the harness's bookkeeping and is
no measurement material. With LANG_BMB set, the committed history file must
be what `survey` writes from lang-bmb's history. REAL_SLOW=1 (with BMB and
LANG_BMB) adds a replay of the first commits of the real history through
arm b1.

    python3 bench/real/test_real.py
    REAL_SLOW=1 LANG_BMB=.. BMB=.. python3 bench/real/test_real.py
"""
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import real  # noqa: E402


def sh(repo, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid", GIT_AUTHOR_DATE="2026-01-01T00:00:00Z",
               GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return r.stdout.strip()


def put(repo, path, text):
    p = os.path.join(repo, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def fixture(d):
    """A repository of six commits: the crate alone, the port's first file,
    a twin, a commit that touches neither side, a Rust-only commit, and a
    BMB-only commit made on a side branch and merged."""
    repo = os.path.join(d, "repo")
    os.makedirs(repo)
    sh(repo, "init", "-q", "-b", "main")
    put(repo, "compiler/src/a.rs", "fn one() -> i64 {\n    1\n}\n\nfn two() -> i64 {\n    2\n}\n")
    put(repo, "Cargo.toml", "[workspace]\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "crate")
    c = {"crate": sh(repo, "rev-parse", "HEAD")}
    put(repo, "selfhost/a.bmb", "fn one() -> i64 {\n    1\n}\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "port one")
    c["port"] = sh(repo, "rev-parse", "HEAD")
    put(repo, "selfhost/a.bmb", "fn one() -> i64 {\n    1\n}\n\nfn two() -> i64 {\n    3\n}\n")
    put(repo, "compiler/src/a.rs", "fn one() -> i64 {\n    1\n}\n\nfn two() -> i64 {\n    3\n}\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "twin")
    c["twin"] = sh(repo, "rev-parse", "HEAD")
    put(repo, "docs/x.md", "text\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "docs")
    c["docs"] = sh(repo, "rev-parse", "HEAD")
    put(repo, "tests/run/t.bmb", "fn main() {}\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "a file the tests read")
    c["data"] = sh(repo, "rev-parse", "HEAD")
    sh(repo, "checkout", "-q", "-b", "side")
    put(repo, "selfhost/a.bmb", "fn one() -> i64 {\n    7\n}\n\nfn two() -> i64 {\n    3\n}\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "side")
    sh(repo, "checkout", "-q", "main")
    sh(repo, "merge", "-q", "--no-ff", "side", "-m", "merge")
    c["merge"] = sh(repo, "rev-parse", "HEAD")
    return repo, c


READS = "\n".join(json.dumps(x) for x in [
    {"def": "a::f", "kind": "fn", "key": "k1", "contract": "c1", "decl": None, "uses": [],
     "reads": [{"kind": "self", "path": "a::f", "digest": "s1"}, {"kind": "callee", "path": "a::g", "digest": "x"}]},
    {"def": "a::g", "kind": "fn", "key": "k2", "contract": "c2", "decl": None, "uses": [],
     "reads": [{"kind": "self", "path": "a::g", "digest": "s2"}]},
    {"def": "std::num::abs", "kind": "fn", "key": "k", "contract": "c", "decl": None, "uses": [],
     "reads": [{"kind": "self", "path": "std::num::abs", "digest": "s"}]},
    {"type": "a::T", "digest": "t1"},
])


class Bookkeeping(unittest.TestCase):
    def test_survey_classifies_the_commits(self):
        with tempfile.TemporaryDirectory() as d:
            repo, c = fixture(d)
            head, rows = real.survey_rows(repo, c["port"], c["merge"])
            self.assertEqual(head["range_commits"], 5)          # first-parent: the side commit is inside the merge
            self.assertEqual([r["commit"] for r in rows], [c["port"], c["twin"], c["data"], c["merge"]])
            self.assertEqual([(r["bmb"], r["rust"], r["rust_crate"], r["rust_src"]) for r in rows],
                             [(True, False, False, False), (True, True, True, True),
                              (False, True, False, False), (True, False, False, False)])
            self.assertEqual(rows[1]["bmb_lines"], [4, 0])
            self.assertEqual(rows[3]["bmb_lines"], [1, 1])      # the merge counts against its first parent
            self.assertEqual([r["k"] for r in rows], [0, 1, 2, 3])
            self.assertEqual(real.survey_text(repo, c["port"], c["merge"]), real.survey_text(repo, c["port"], c["merge"]))

    def test_rust_function_diff(self):
        with tempfile.TemporaryDirectory() as d:
            repo, c = fixture(d)
            self.assertEqual(real.rust_diff(repo, c["twin"]), {"added": [], "removed": [], "changed": ["a::two"]})

    def test_cherry_pick_onto_an_older_tree(self):
        with tempfile.TemporaryDirectory() as d:
            repo, c = fixture(d)
            work = os.path.join(d, "w")
            subprocess.run(["git", "clone", "-q", repo, work], check=True)
            # the merge's change (one() to 7) onto the tree before the twin: one() is there, it applies
            self.assertTrue(real.cherry(work, c["port"], c["merge"], ["selfhost"]))
            self.assertIn("7", open(os.path.join(work, "selfhost", "a.bmb")).read())
            self.assertNotIn("two", open(os.path.join(work, "selfhost", "a.bmb")).read())
            # onto the tree before the port: the file is not there
            self.assertFalse(real.cherry(work, c["crate"], c["merge"], ["selfhost"]))

    def test_definition_diff(self):
        old = real.parse_reads(READS)
        self.assertEqual(sorted(old[0]), ["a::f", "a::g"])       # the library's definitions are left out
        self.assertEqual(old[0]["a::f"]["rows"], 2)
        new_text = (READS.replace('"s2"', '"s2b"').replace('"k2"', '"k2b"')   # g rewritten
                    .replace('"k1"', '"k1b"')                                 # f's key follows, f not written
                    .replace('"t1"', '"t2"'))
        new_text += "\n" + json.dumps({"def": "a::h", "kind": "spec fn", "key": "k3", "contract": "c3", "decl": None,
                                       "uses": [], "reads": [{"kind": "self", "path": "a::h", "digest": "s3"}]})
        diff = real.def_diff(old, real.parse_reads(new_text))
        self.assertEqual(diff["added"], ["a::h"])
        self.assertEqual(diff["changed"], ["a::g"])
        self.assertEqual(diff["key_only"], ["a::f"])
        self.assertEqual(diff["types_changed"], ["a::T"])
        self.assertEqual(real.def_diff(({}, {}), old)["added"], ["a::f", "a::g"])

    def test_a_cut_line_is_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.jsonl")
            with open(p, "w") as f:
                f.write('{"header": true, "machine": {}}\n{"arm": "b1", "k": 0}\n{"arm": "b1", "k"')
            head, rows = real.load(p)
            self.assertEqual([r["k"] for r in rows], [0])
            real.rewrite_whole_lines(p)
            self.assertEqual(len(open(p).read().splitlines()), 2)

    def test_what_is_left_to_measure(self):
        commits = [{"k": k, "bmb": k != 2, "rust": k in (1, 2, 4)} for k in range(6)]
        want, warm = real.todo(commits, [], "b1", "bmb", 0, None)
        self.assertEqual(([c["k"] for c in want], warm), ([0, 1, 3, 4, 5], None))
        want, warm = real.todo(commits, [], "b1", "bmb", 3, 4)
        self.assertEqual(([c["k"] for c in want], warm["k"]), ([3, 4], 1))     # a slice warms up on the commit before it
        rows = [{"arm": "b1", "k": 1, "initial": True}, {"arm": "b1", "k": 3}, {"arm": "rust", "k": 4}]
        want, warm = real.todo(commits, rows, "b1", "bmb", 3, 4)
        self.assertEqual(([c["k"] for c in want], warm), ([4], None))          # a continuation does not warm up again
        want, warm = real.todo(commits, rows, "rust", "rust", 0, None)
        self.assertEqual([c["k"] for c in want], [1, 2])

    def test_reading_a_proof_and_a_test_run(self):
        out = "\n".join([json.dumps({"def": "a::f", "status": "verified"}), json.dumps({"def": "a::g", "status": "failed"}),
                         json.dumps({"severity": "error", "code": "E0801"}), "not json"])
        count, bad, codes = real.statuses(out)
        self.assertEqual((count, bad, codes), ({"verified": 1, "failed": 1}, [["a::g", "failed"]], {"E0801": 1}))
        text = ("test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.1s\n"
                "test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1s\n")
        self.assertEqual(real.tests_summary(text), (15, 2, 1))

    def test_cpu_is_the_childs(self):
        cpu, wall, out, err, code = real.measure([sys.executable, "-c",
                                                  "x=0\nfor i in range(3000000): x+=i\nprint(x); raise SystemExit(3)"])
        self.assertEqual(code, 3)
        self.assertTrue(out.strip().isdigit())
        self.assertGreater(cpu, 0.01)
        self.assertGreater(wall, 0.01)


def rows_fixture():
    """Rows of a made-up run (a fixture of the table's arithmetic)."""
    m = {"cpus": 4, "cpu": "fixture", "load": 0.1, "commit": "0" * 40, "dirty": False, "harness": "not frozen (draft)",
         "bmb_sha": "f" * 64, "bmb_commit": "c" * 40}
    hist = [{"header": True, "first": "a", "last": "b"}] + [
        {"k": 0, "commit": "c0", "bmb": True, "rust": True, "rust_crate": True, "rust_src": True},
        {"k": 1, "commit": "c1", "bmb": True, "rust": True, "rust_crate": False, "rust_src": False},
        {"k": 2, "commit": "c2", "bmb": False, "rust": True, "rust_crate": True, "rust_src": True},
        {"k": 3, "commit": "c3", "bmb": True, "rust": True, "rust_crate": True, "rust_src": True}]
    rust = lambda k, b, tb, t: {"arm": "rust", "k": k, "commit": f"c{k}", "ok": True, "cpu": b + tb + t, "wall": b + tb + t,  # noqa: E731
                                "cost": {"build": [b, b, 0], "test_build": [tb, tb, 0], "tests": [t, t, 0]}}
    b1 = lambda k, c, **kw: {"arm": "b1", "k": k, "commit": f"c{k}", "ok": True, "exit": 0, "cpu": c, "wall": c,  # noqa: E731
                             "gate": "build", **kw}
    rows = [{"header": True, "registered": False, "machine": m},
            b1(0, 100.0, initial=True), b1(0, 10.0), b1(1, 20.0), b1(3, 30.0), b1(3, 5.0, noop=True),
            rust(0, 1.0, 2.0, 40.0), rust(1, 0.5, 0.5, 40.0), rust(2, 1.0, 2.0, 40.0), rust(3, 1.0, 2.0, 40.0)]
    return hist, rows


class Table(unittest.TestCase):
    def test_accounts_and_lines(self):
        hist, rows = rows_fixture()
        by = {c["k"]: c for c in hist[1:]}
        data = rows[1:]
        self.assertEqual(sum(v[0] for v in real.account(data, "B1", by).values()), 60.0)   # warm-up and no-op are not in it
        self.assertEqual(sum(v[0] for v in real.account(data, "R1", by).values()), 170.0)
        self.assertEqual(sum(v[0] for v in real.account(data, "R1c", by).values()), 129.0)  # k=1 changes no crate file
        self.assertEqual(sum(v[0] for v in real.account(data, "Rbt", by).values()), 9.0)     # as R1c: the crate's commits
        self.assertEqual(sum(v[0] for v in real.account(data, "Rb", by).values()), 3.0)
        with tempfile.TemporaryDirectory() as d:
            h, r = os.path.join(d, "h.jsonl"), os.path.join(d, "r.jsonl")
            open(h, "w").write("".join(json.dumps(x) + "\n" for x in hist))
            open(r, "w").write("".join(json.dumps(x) + "\n" for x in rows))
            out = io.StringIO()
            real.table(SimpleNamespace(results=[r], history=h, complete=1), file=out)
            text = out.getvalue()
        self.assertIn("PILOT: not a registered run", text)
        self.assertIn("ratio 0.465: BMB cheaper", text)          # all commits: 60 / 129
        self.assertIn("ratio 6.667: BMB dearer", text)           # 60 against the builds alone, 9
        self.assertIn("twins (selfhost and compiler/src in one commit): 2 commits", text)
        self.assertIn("after the port was complete: 2 commits", text)
        self.assertIn("unchanged tree (k=3): CPU 5.0 s", text)

    def test_the_proof_alone_and_the_components(self):
        hist, rows = rows_fixture()
        by = {c["k"]: c for c in hist[1:]}
        proof = [dict(r, gate="verify", cpu=r["cpu"] / 2, wall=r["wall"] / 2) for r in rows[1:] if r["arm"] == "b1"]
        data = rows[1:] + proof
        self.assertEqual(sum(v[0] for v in real.account(data, "B1", by).values()), 60.0)   # the proof-only rows are not B1
        self.assertEqual(sum(v[0] for v in real.account(data, "B1p", by).values()), 30.0)
        self.assertEqual(sum(v[0] for v in real.account(data, "Rtb", by).values()), 6.0)
        self.assertEqual(sum(v[0] for v in real.account(data, "Rtr", by).values()), 120.0)
        with tempfile.TemporaryDirectory() as d:
            h, r = os.path.join(d, "h.jsonl"), os.path.join(d, "r.jsonl")
            open(h, "w").write("".join(json.dumps(x) + "\n" for x in hist))
            open(r, "w").write("".join(json.dumps(x) + "\n" for x in rows + proof))
            out = io.StringIO()
            real.table(SimpleNamespace(results=[r], history=h, complete=1), file=out)
            text = out.getvalue()
        # all commits: proof 30, build 60 - 30; crate commits 0, 2, 3: builds 3, test builds 6, test runs 120
        self.assertIn("BMB proof 30.0, BMB product build (B1 less the proof-only replay, 3 commits) 30.0; "
                      "Rust product build 3.0, test build 6.0, test run 120.0", text)
        self.assertIn("proof / (test build + test run): ratio 0.238: BMB cheaper", text)
        self.assertIn("proof / test build (no test run): ratio 5.000: BMB dearer", text)
        self.assertIn("b1: 3 commits, 3 pass the gate (build)", text)

    def test_the_differential_tests_are_charged_beside_the_proof(self):
        hist, rows = rows_fixture()
        by = {c["k"]: c for c in hist[1:]}
        bd = lambda k, c, **kw: {"arm": "bd", "k": k, "commit": f"c{k}", "ok": True, "exit": 0, "cpu": c, "wall": c,  # noqa: E731
                                 "cases": 2, "cost": {"ref_build": [7.0, 7.0, 0], "difftest": [c, c, 0]}, **kw}
        proof = [dict(r, gate="verify", cpu=r["cpu"] / 2, wall=r["wall"] / 2) for r in rows[1:] if r["arm"] == "b1"]

        def text_of(extra):
            with tempfile.TemporaryDirectory() as d:
                h, r = os.path.join(d, "h.jsonl"), os.path.join(d, "r.jsonl")
                open(h, "w").write("".join(json.dumps(x) + "\n" for x in hist))
                open(r, "w").write("".join(json.dumps(x) + "\n" for x in rows + proof + extra))
                out = io.StringIO()
                real.table(SimpleNamespace(results=[r], history=h, complete=1), file=out)
                return out.getvalue()

        absent = {"arm": "bd", "k": 0, "commit": "c0", "ok": True, "absent": True, "cpu": 0.0, "wall": 0.0,
                  "cost": {}, "cases": 0}
        full = [absent, bd(1, 30.0), bd(3, 39.0)]
        self.assertEqual(sum(v[0] for v in real.account(full, "Bd", by).values()), 69.0)   # the reference build is not in it
        text = text_of(full)
        self.assertIn("bd: 3 commits, 2 have differential tests (4 case runs), 2 pass them", text)
        self.assertIn("reference builds 14.0 CPU s (not charged)", text)
        self.assertIn("(C_B1 + C_Bd) / C_R1c:  ratio 1.000: cannot be judged", text)      # (60 + 69) / 129
        self.assertIn("(C_B1 + C_Bd) / C_Rbt:  ratio 14.333: BMB dearer", text)           # 129 / 9
        self.assertIn("(proof + Bd) / (test build + test run):  ratio 0.786: BMB cheaper", text)   # (30 + 69) / 126
        # a commit without a bd row is not a cost of zero: the lines are not printed
        text = text_of([absent, bd(1, 30.0)])
        self.assertIn("with the differential tests: not judged, bd covers 2 of the 3 b1 commits", text)
        self.assertNotIn("(C_B1 + C_Bd)", text)
        self.assertNotIn("(proof + Bd)", text)
        failing = bd(3, 39.0, ok=False, exit=1, differing=["sha256"])
        self.assertIn("fails: k=3 c3 exit 1 ['sha256']", text_of([absent, bd(1, 30.0), failing]))

    def test_a_tree_without_the_tests_costs_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(real.diff_step(d), {"ok": True, "absent": True, "cpu": 0.0, "wall": 0.0, "cost": {}, "cases": 0})

    def test_line_5_compares_definition_by_definition(self):
        b = lambda arm, k, bad, ok=True, **kw: {"arm": arm, "k": k, "commit": f"c{k}", "ok": ok, "gate": "build",  # noqa: E731
                                                "cpu": 1.0, "wall": 1.0, "unverified": bad, **kw}
        # every definition verifies from nothing: compared, and nothing was tested
        self.assertEqual(real.reuse_audit([b("b1", 0, []), b("b0", 0, [])]), (1, 0, [], 0))
        # both reject the same definition: exercised, holds
        bad = [["m::f", "failed"]]
        self.assertEqual(real.reuse_audit([b("b1", 1, bad, ok=False), b("b0", 1, bad, ok=False)]), (1, 1, [], 0))
        # the kept cache verifies what the empty one rejects: refuted, by name
        self.assertEqual(real.reuse_audit([b("b1", 2, []), b("b0", 2, bad, ok=False)]), (1, 1, [(2, "m::f")], 0))
        # the tree fails from nothing with no definition to name
        self.assertEqual(real.reuse_audit([b("b1", 3, []), b("b0", 3, [], ok=False)]), (1, 1, [(3, None)], 0))
        # a warm-up row, a row of the other gate and a row without the record are not compared
        old = {"arm": "b0", "k": 4, "commit": "c4", "ok": True, "gate": "build", "cpu": 1.0, "wall": 1.0}
        self.assertEqual(real.reuse_audit([b("b1", 4, [], initial=True), b("b1", 4, [], gate="verify"), b("b1", 4, []), old,
                                           b("b0", 5, bad)]), (0, 0, [], 1))
        self.assertEqual(real.statuses('{"def":"b","status":"failed"}\n{"def":"a","status":"timeout"}\n{"def":"c","status":"verified"}')[1],
                         [["a", "timeout"], ["b", "failed"]])

    def test_the_commits_of_the_audit(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "defs.jsonl")
            t = lambda a, c, r: {"types_added": a, "types_changed": c, "types_removed": r}  # noqa: E731
            rows = [{"header": True}, {"k": 0, "commit": "c0", "bmb": t(["T"], [], [])}, {"k": 1, "commit": "c1", "bmb": t([], [], [])},
                    {"k": 2, "commit": "c2"}, {"k": 3, "commit": "c3", "bmb": t([], ["T"], [])},
                    {"k": 4, "commit": "c4", "bmb": t([], [], ["T"])}]
            open(f, "w").write("".join(json.dumps(x) + "\n" for x in rows))
            self.assertEqual(real.b0_commits("types:" + f), {0, 3, 4})
        self.assertEqual(real.b0_commits("2,5"), {2, 5})
        self.assertEqual(real.b0_commits(None), set())

    def test_the_band(self):
        self.assertIn("cannot be judged", real.verdict(95.0, 100.0))
        self.assertIn("BMB dearer", real.verdict(111.0, 100.0))
        self.assertIn("BMB cheaper", real.verdict(89.0, 100.0))


FAKE_BMB = """#!/usr/bin/env python3
# A stand-in compiler for the carry tests: it prints one verified definition
# per entry the cache holds when it starts, then adds its own entry and sleeps
# (so that a kill can land inside a row after the cache was written).
import json, os, sys, time
a = sys.argv[1:]
cache = a[a.index("--cache") + 1]
os.makedirs(cache, exist_ok=True)
for name in sorted(os.listdir(cache)):
    print(json.dumps({"def": name, "status": "verified"}))
open(os.path.join(cache, "e%d" % len(os.listdir(cache))), "w").close()
stats = a[a.index("--stats") + 1]
open(stats, "w").write(json.dumps({"hits": 0}) + "\\n")
time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
"""


class Carry(unittest.TestCase):
    """bench/real/carry.py and the stop and cut handling of `real.py run`:
    a run killed inside a row (as a restart of the machine kills it) is
    continued, the cut row is recorded and measured again from the cache as
    it was before it, and every start and continuation is written down."""

    def setup(self, d):
        repo, c = fixture(d)
        bmb = os.path.join(d, "bmb")
        put(d, "bmb", FAKE_BMB)
        os.chmod(bmb, 0o755)
        hist = os.path.join(d, "h.jsonl")
        with open(hist, "w", encoding="utf-8") as f:
            f.write(real.survey_text(repo, c["port"], c["merge"]))
        work, out, cd = os.path.join(d, "w"), os.path.join(d, "r.jsonl"), os.path.join(d, "carry")
        spec = os.path.join(d, "spec.json")
        with open(spec, "w", encoding="utf-8") as f:
            json.dump({"steps": [[sys.executable, os.path.join(HERE, "real.py"), "run", hist, "--work", work,
                                  "--out", out, "--arms", "b1", "--allow-load"]],
                       "env": {"LANG_BMB": repo, "BMB": bmb, "FAKE_SLEEP": "1.5"}}, f)
        return work, out, cd, spec

    def wait(self, cond, what, limit=60):
        t = 0.0
        while not cond():
            time.sleep(0.1)
            t += 0.1
            if t > limit:
                raise AssertionError("timed out waiting for " + what)

    def test_a_killed_run_is_continued_and_the_cut_row_measured_again(self):
        import carry
        with tempfile.TemporaryDirectory() as d:
            work, out, cd, spec = self.setup(d)
            carry.start(cd, spec)
            marker = os.path.join(work, "inprogress.json")
            self.wait(lambda: os.path.exists(marker) and json.load(open(marker))["k"] == 1, "the second row")
            self.wait(lambda: len(os.listdir(os.path.join(work, "cache-b1"))) == 2, "the cut row's cache entry")
            os.killpg(carry.alive(cd), signal.SIGKILL)           # what a restart of the machine does
            self.wait(lambda: carry.alive(cd) is None, "the kill")
            self.assertEqual(carry.state(cd), "not running")
            carry.ensure(cd)
            self.wait(lambda: carry.state(cd) == "finished", "the continued run")
            _, rows = real.load(out)
            self.assertEqual([(r["k"], bool(r.get("cut"))) for r in rows], [(0, False), (1, True), (1, False), (3, False)])
            self.assertTrue(rows[1]["cache_restored"])
            # measured again from the cache as it was before the cut row: one entry, not two
            self.assertEqual(rows[2]["status"], {"verified": 1})
            self.assertEqual(rows[3]["status"], {"verified": 2})
            ev = [e["event"] for e in carry.events(cd)]
            self.assertEqual(ev[0], "start")
            self.assertIn("continued", ev)
            cont = next(e for e in carry.events(cd) if e["event"] == "continued")
            self.assertEqual(cont["previous"]["event"], "step_start")   # a kill, not a stop
            self.assertFalse(cont["restarted"])                         # same boot id here
            self.assertEqual(ev[-1], "finished")
            head, _ = real.load(out)
            self.assertEqual(len(head["continued"]), 1)                 # a header line per start
            text = io.StringIO()
            real.table(SimpleNamespace(results=[out], history=os.path.join(d, "h.jsonl"), complete=None), file=text)
            self.assertIn("cut: b1 k=1", text.getvalue())

    def test_a_stop_waits_for_the_row_and_resume_finishes(self):
        import carry
        with tempfile.TemporaryDirectory() as d:
            work, out, cd, spec = self.setup(d)
            carry.start(cd, spec)
            marker = os.path.join(work, "inprogress.json")
            self.wait(lambda: os.path.exists(marker), "the first row")
            carry.stop(cd)
            self.assertEqual(carry.state(cd), "stopped")
            self.assertEqual(carry.events(cd)[-1]["event"], "stopped")
            _, rows = real.load(out)
            self.assertFalse(any(r.get("cut") for r in rows))          # it stopped between rows
            self.assertFalse(os.path.exists(marker))
            self.assertEqual(carry.ensure(cd), 0)                       # a stop is not undone by ensure
            self.assertEqual(carry.state(cd), "stopped")
            carry.resume(cd)
            self.wait(lambda: carry.state(cd) == "finished", "the resumed run")
            _, rows = real.load(out)
            self.assertEqual([r["k"] for r in rows], [0, 1, 3])

    def test_a_failing_step_is_left_to_a_person_after_three(self):
        import carry
        with tempfile.TemporaryDirectory() as d:
            cd = os.path.join(d, "carry")
            spec = os.path.join(d, "spec.json")
            with open(spec, "w", encoding="utf-8") as f:
                json.dump({"steps": [[sys.executable, "-c", "raise SystemExit(3)"]]}, f)
            carry.start(cd, spec)
            for _ in range(2):
                self.wait(lambda: carry.state(cd) == "not running", "the failure")
                carry.ensure(cd)
            self.wait(lambda: carry.state(cd) == "failing", "the third failure")
            self.assertEqual(carry.ensure(cd), 1)


class Quiet(unittest.TestCase):
    """A run waits for the load to fall, a bounded time, before it refuses."""

    def go(self, loads, allow=False):
        seq = iter(loads)
        saved = (os.getloadavg, time.sleep)
        os.getloadavg, time.sleep = (lambda: (next(seq), 0, 0)), (lambda s: None)
        try:
            return real.quiet(allow)
        finally:
            os.getloadavg, time.sleep = saved

    def test_waits_until_quiet(self):
        self.assertEqual(self.go([1.2, 0.9, 0.5]), (0.5, 60))

    def test_gives_up_after_the_bound(self):
        load, waited = self.go([2.0] * 100)
        self.assertEqual((load, waited), (2.0, real.QUIET_WAIT))

    def test_allowed_load_does_not_wait(self):
        self.assertEqual(self.go([3.0], allow=True), (3.0, 0))


class Registered(unittest.TestCase):
    """Which run is the registered one: the frozen history, every hash of
    MANIFEST holding, the compiler's included."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.saved = (real.HERE, real.MANIFEST, real.HISTORY)
        real.HERE, real.MANIFEST, real.HISTORY = (self.d, os.path.join(self.d, "MANIFEST"),
                                                  os.path.join(self.d, "history.jsonl"))
        for name, text in (("history.jsonl", "{}\n"), ("real.py", "x\n"), ("bmb", "compiler\n")):
            with open(os.path.join(self.d, name), "w", encoding="utf-8") as f:
                f.write(text)
        self.bmb = os.path.join(self.d, "bmb")

    def tearDown(self):
        real.HERE, real.MANIFEST, real.HISTORY = self.saved
        shutil.rmtree(self.d)

    def manifest(self, names):
        with open(real.MANIFEST, "w", encoding="utf-8") as f:
            f.write("# a comment\n\n")
            for n in names:
                f.write(f"{real.sha(os.path.join(self.d, n))}  {n}\n")

    def test_without_a_manifest_nothing_is_registered(self):
        self.assertFalse(real.registered(real.HISTORY, self.bmb))

    def test_every_hash_holds(self):
        self.manifest(["history.jsonl", "real.py", "bmb"])
        self.assertTrue(real.registered(real.HISTORY, self.bmb))

    def test_another_history_is_not_registered(self):
        self.manifest(["history.jsonl", "real.py", "bmb"])
        other = os.path.join(self.d, "slice.jsonl")
        shutil.copy(real.HISTORY, other)
        self.assertFalse(real.registered(other, self.bmb))

    def test_a_changed_file_or_compiler_is_refused(self):
        self.manifest(["history.jsonl", "real.py", "bmb"])
        for name in ("real.py", "bmb"):
            with open(os.path.join(self.d, name), "a", encoding="utf-8") as f:
                f.write("changed\n")
            with self.assertRaises(SystemExit) as e:
                real.registered(real.HISTORY, self.bmb)
            self.assertIn(name, str(e.exception))
            self.manifest(["history.jsonl", "real.py", "bmb"])


@unittest.skipUnless(os.environ.get("LANG_BMB"), "LANG_BMB is not set")
class History(unittest.TestCase):
    def test_the_committed_history_is_the_survey(self):
        import lang_bmb
        want = open(os.path.join(HERE, "history.jsonl"), encoding="utf-8").read()
        head = json.loads(want.splitlines()[0])
        self.assertEqual(real.survey_text(lang_bmb.root(), head["first"], head["last"]), want)


@unittest.skipUnless(os.environ.get("REAL_SLOW") and os.environ.get("LANG_BMB"), "REAL_SLOW=1 with LANG_BMB and BMB")
class Slow(unittest.TestCase):
    def test_b1_on_the_first_commits_and_a_continuation(self):
        with tempfile.TemporaryDirectory() as d:
            hist = os.path.join(d, "history.jsonl")      # a copy: the frozen file would be the registered run
            shutil.copy(os.path.join(HERE, "history.jsonl"), hist)
            out = os.path.join(d, "r.jsonl")
            ns = SimpleNamespace(history=hist, work=os.path.join(d, "w"), out=out, arms="b1", start=0, upto=1,
                                 b0_at=None, noop=True, gate="verify", allow_load=True, rust_trigger="any")
            real.run(ns)
            head, rows = real.load(out)
            self.assertFalse(head["registered"])
            self.assertEqual([(r["k"], r["ok"], bool(r.get("noop"))) for r in rows], [(0, True, False), (1, True, False), (1, True, True)])
            self.assertGreater(rows[1]["status"]["verified"], rows[0]["status"]["verified"])
            self.assertLess(rows[2]["cpu"], rows[1]["cpu"])
            ns.noop = False
            real.run(ns)                                  # nothing is left: a header line and no row
            head, rows = real.load(out)
            self.assertEqual(len(rows), 3)
            self.assertEqual(len(head["continued"]), 1)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
