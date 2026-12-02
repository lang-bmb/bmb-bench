#!/usr/bin/env python3
"""Trunk replay: what one trunk does with commits written against a stale
head (the deterministic layer of the concurrent-work measurement, H-TRUNK).

A BCB history (bench/bcb/history.py) is replayed as a trunk. Commit k is
taken as written against the trunk as it was W commits earlier (the window,
`--window`): the head after commit k-1-W. When the commit, applied alone to
that base, does not check and prove, or one of its edits changes nothing
there, the base is walked forward until it does (the commits it depends on
were already there when it was written). What a commit wrote is its edits
reduced to what they change on its base (`effective`). Each arm keeps its
own trunk and decides, per commit, whether it enters:

  T  BMB, by verdict. The changes between the base and the head are one edit,
     the commit the other; judge.py gives the commutation verdict from the
     three versions. Independent: it enters. Conflicting with disjoint write
     sets: the overlapping readers are re-proved on the definition-level
     merge, and it enters when they prove. Otherwise it is sent back. An
     accepted commit is built (the B1 command through the arm's cache, the
     commit's own proof put there first); both are charged.
  F  BMB, the whole gate at every merge: the definition-level merge is built
     and proved whole through the kept incremental cache (the B1 command of
     bench/bcb: `bmb build --cache`, then the remaining tests).
  G  Rust, branch and merge: `git merge-file` per unit file; a conflict sends
     the commit back; a clean merge is built and the tests the R2 rule of
     bench/bcb selects are run.
  Q  Rust, merge queue: as G, but W commits are merged and tested as one
     batch; a failing batch is bisected.
  FQ BMB, merge queue (named with --arms only): as Q, with F's merge and
     gate: W commits merged at definition level, gated once, bisected.

A commit that is sent back is not on that arm's trunk afterwards. A later
commit whose base (the arm's own trunk at that point) no longer takes it
alone is `orphaned` and skipped.

Per commit and arm one JSONL row: the outcome, the CPU (user + sys, `wait4`)
and wall time of the commands the trunk ran, counts, and the ground truth of
the commit on that trunk (BMB: the whole proof; Rust: the oracle with the
large input set, `rtests.strong_cases`), from which integration failures and
false send-backs are counted. README.md has the row fields.

  trunk.py run HISTORY.jsonl --work DIR --out R.jsonl --window W
               [--arms t,f,g,q|t,f,fq,g,q] [--upto N] [--variant world|none]
               [--f-gate build|verify] [--truth cache|cold]
           (the same command continues a stopped run)
  trunk.py pairs --work DIR --out R.jsonl [--limit N]
           (the frozen semantic-conflict pairs as two-commit trunks, arms T, G)
  trunk.py table R.jsonl...     (counts, cumulative CPU, the registered verdict lines)
  trunk.py manifest [--write]   (MANIFEST: the pair set and, once frozen, the harness)

Uses $BMB or target/release/bmb (copied to DIR/bin/bmb on the first run and
used from there), cargo and git.
"""
import argparse
import copy
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(BENCH, "bcb"))
sys.path.insert(0, HERE)
sys.path.append(BENCH)  # last: bench/ has directories named like modules of bench/bnb
import bcb  # noqa: E402
import history  # noqa: E402
import rtests  # noqa: E402
import judge  # noqa: E402
import lang_bmb  # noqa: E402
import semantic  # noqa: E402

ARMS = ("t", "f", "g", "q")  # the default arms (the registered design)
ALL_ARMS = ("t", "f", "fq", "g", "q")
WINDOWS = (1, 2, 4, 8, 16)
REGISTERED = ("body-heavy-1k.jsonl", "contract-heavy-1k.jsonl")  # the cells of the verdict lines
BAND = (0.9, 1.1)  # host variation (bench/bcb/results/inf19): a cost ratio inside cannot be judged
HARNESS = ("trunk.py", "judge.py", "semantic.py")


def total(cost, i):
    """Sum of field i (1: CPU, 2: wall) over a cost dictionary {kind: [calls, cpu, wall]}."""
    return round(sum(c[i] for c in cost.values()), 4)


def read_lines(path):
    """The lines of a text file; none when it is not there."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def rounded(cost):
    return {k: [n, round(c, 4), round(w, 4)] for k, (n, c, w) in cost.items()}


# ------------------------------------------------------------ plans and bases

def apply(tree, edits):
    """(a copy of the plan `tree` with `edits` applied, None), or (None, the
    error's name) when they do not apply to it."""
    t = copy.deepcopy(tree)
    try:
        for e in edits:
            t.apply(copy.deepcopy(e))
    except Exception as err:  # noqa: BLE001 - the renderers raise several kinds on a plan the edit does not fit
        return None, type(err).__name__
    return t, None


def choice_form(ch):
    """A definition's choices in one form (the history file has lists, the plan tuples)."""
    return None if ch is None else {**ch, "callees": [list(c) for c in ch["callees"]]}


def effective_edit(tree, e):
    """Edit `e` reduced to what it changes in the plan `tree`, or None when
    it changes nothing there."""
    unit = tree.units[e["unit"]]
    names = {d[0] for d in unit.defs}
    if e["op"] == "add":
        return e if e["def"] not in names else None
    if e["op"] == "remove":
        defs = [n for n in e["defs"] if n in names]
        return {**e, "defs": defs} if defs else None
    info = tree.find(e["unit"], e["def"])[2]
    out = {k: v for k, v in e.items() if k not in ("set", "choices", "new")}
    kept = {"set": {f: v for f, v in e.get("set", {}).items() if info.get(f) != v},
            "choices": e["choices"] if "choices" in e and choice_form(e["choices"])
            != choice_form(unit.choices.get(e["def"])) else None,
            "new": [d for d in e.get("new", []) if d["name"] not in names]}
    out.update({k: v for k, v in kept.items() if v})
    return out if len(out) > len(e) - sum(1 for k in kept if k in e) else None


def effective(tree, edits):
    """A commit's edits reduced to what they change in the plan `tree`, which
    they apply to. An edit records resulting values, so on another tree than
    the one it was drawn on it can set a field to what it already holds: the
    commit did not write that field (leaving it in would undo, in a merge,
    what the trunk wrote there), and an edit that changes nothing at all was
    written knowing a commit this tree lacks."""
    t, out = copy.deepcopy(tree), []
    for e in edits:
        r = effective_edit(t, e)
        if r is not None:
            out.append(r)
        t.apply(copy.deepcopy(e))
    return out


def base_index(k, window, ok):
    """The commit whose head commit k is taken as written against: k-1-window,
    walked forward until `ok(k, b)` (commit k applied alone to the head after
    commit b changes it with every edit, checks and proves). The head after
    k-1 is where the history put it, so the walk ends there without asking."""
    b = max(0, k - 1 - window)
    while b < k - 1 and not ok(k, b):
        b += 1
    return b


def written(base, other):
    """The definitions (unit, name) whose BMB text differs between two plans."""
    out = set()
    for u in range(base.n_units):
        x, y = base.text[("bmb", u)], other.text[("bmb", u)]
        if x != y:
            out |= {(u, n) for n in bcb.changed_defs(bcb.block_map(x, "bmb"), bcb.block_map(y, "bmb"))}
    return out


def overlap(base, head, theirs):
    """The definitions both the trunk (base -> head) and the commit (base ->
    theirs) wrote: with any, there is no definition-level merge."""
    return written(base, head) & written(base, theirs)


def rust_texts(tree):
    return {u: tree.text[("rust", u)] for u in range(tree.n_units)}


class TextTree:
    """What bcb.RustSelect reads of a tree: the unit count and the Rust texts."""

    def __init__(self, texts):
        self.n_units = len(texts)
        self.text = {("rust", u): t for u, t in texts.items()}


def text_merge(base, ours, theirs, work, cost):
    """Three-way merge of unit texts ({unit: text}) by `git merge-file`:
    (merged texts, units with a conflict). The cost of git goes to `cost`."""
    merged, conflicts = {}, 0
    os.makedirs(work, exist_ok=True)
    for u in sorted(base):
        o, x, y = base[u], ours[u], theirs[u]
        if x == y or y == o:
            merged[u] = x
            continue
        if x == o:
            merged[u] = y
            continue
        paths = []
        for name, text in (("ours", x), ("base", o), ("theirs", y)):
            p = os.path.join(work, f"{u}-{name}")
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            paths.append(p)
        code, out, cpu, wall = judge.call(["git", "merge-file", "-p", *paths])
        judge.add_cost(cost, "merge", 1, cpu, wall)
        conflicts += code != 0
        merged[u] = out
    return merged, conflicts


# -------------------------------------------------------------- cargo helpers

def cargo_env(rs):
    return dict(os.environ, CARGO_TARGET_DIR=os.path.join(rs, "target"))


def test_build(rs, env, cost):
    """`cargo test --no-run`: the test executable, or None when the crate does
    not build."""
    code, out, cpu, wall = judge.call(["cargo", "test", "--offline", "--no-run", "--message-format=json"],
                                      cwd=rs, env=env)
    judge.add_cost(cost, "test_build", 1, cpu, wall)
    if code != 0:
        return None
    exe = [m["executable"] for m in map(json.loads, (x for x in out.splitlines() if x.startswith("{")))
           if m.get("reason") == "compiler-artifact" and m.get("executable")]
    assert len(exe) == 1, exe
    return exe[0]


def tests_pass(exe, names, all_names, cost):
    """Runs the named tests of a test executable; whether all passed."""
    if not names:
        return True
    args = [exe, "--test-threads", "1", "-q"]
    if all_names is None or set(names) != set(all_names):
        args += ["--exact"] + sorted(names)
    _, out, cpu, wall = judge.call(args)
    judge.add_cost(cost, "tests", 1, cpu, wall)
    m = re.search(r"test result: ok\. (\d+) passed", out)
    return bool(m) and int(m.group(1)) == len(names)


class RustWs:
    """A cargo workspace that follows one trunk: its files, the R2 test
    selection (bcb.RustSelect) and the gate."""

    def __init__(self, path):
        self.rs, self.env = path, cargo_env(path)
        self.texts = self.sel = self.cand = self.changed = None

    def start(self, tree, fresh, cost):
        """Brings the workspace to `tree`; `fresh` also builds it and runs
        every test (the warm-up; a failure there is fatal)."""
        bcb.sync_tree(tree, self.rs + "-bmb-unused", self.rs)
        self.texts = rust_texts(tree)
        self.sel = self.selector()
        if not fresh:
            return
        code, _, cpu, wall = judge.call(["cargo", "build", "--offline"], cwd=self.rs, env=self.env)
        judge.add_cost(cost, "build", 1, cpu, wall)
        exe = test_build(self.rs, self.env, cost) if code == 0 else None
        names = self.sel.step(TextTree(self.texts), set())["all"]
        if exe is None or not tests_pass(exe, names, names, cost):
            sys.exit("trunk: the initial Rust tree does not build or fails its tests")

    def selector(self):
        """A selection whose last tested tree is the trunk's."""
        sel = bcb.RustSelect(TextTree(self.texts))
        sel.first = False
        return sel

    def write(self, texts, units):
        for u in units:
            bcb.write_if_changed(os.path.join(self.rs, "src", f"m{u}.rs"), texts[u])

    def gate(self, texts, cost):
        """Builds the candidate `texts` and runs the tests the R2 rule selects
        against the trunk: (passed, reason, tests run). A failing candidate
        is taken out again; a passing one stays until `accept` or `revert`."""
        self.cand = texts
        self.changed = [u for u in sorted(texts) if texts[u] != self.texts[u]]
        self.write(texts, self.changed)
        try:
            st = self.sel.step(TextTree(texts), set(self.changed))
        except Exception:  # noqa: BLE001 - a merged text the selection cannot read; the build decides
            st = None
        ok, reason, n = self.checks(st, cost)
        if not ok:
            self.revert()
        return ok, reason, n

    def checks(self, st, cost):
        code, _, cpu, wall = judge.call(["cargo", "build", "--offline"], cwd=self.rs, env=self.env)
        judge.add_cost(cost, "build", 1, cpu, wall)
        exe = test_build(self.rs, self.env, cost) if code == 0 else None
        if exe is None:
            return False, "build-failed", 0
        if st is None:
            raise RuntimeError("trunk: a merged crate builds but its text could not be read for the test selection")
        names = [st["names"][t] for t in st["R2"]]
        ok = tests_pass(exe, names, st["all"], cost)
        return ok, None if ok else "tests-failed", len(names)

    def accept(self):
        self.texts = self.cand

    def revert(self):
        self.write(self.texts, self.changed)
        self.sel = self.selector()


# -------------------------------------------------------------- ground truth

def oracle_targets(tree, good):
    """The executable definitions of `tree` whose behaviour can differ from
    that of `good`: those that reach, through calls and contract checks (the
    R2 rule on the Rust text), a definition whose text differs."""
    g, g0 = bcb.Graph(tree, "rust"), bcb.Graph(good, "rust")
    changed = bcb.changed_defs(g0.text, g.text)
    return [(u, name, kind, info) for u in range(tree.n_units)
            for name, kind, info in rtests.exec_defs(tree.units[u]) if g.closure((u, name)) & changed]


class Memo:
    """Verdicts kept across runs in a JSONL file: key -> value."""

    def __init__(self, path):
        self.path, self.values = path, {}
        for line in read_lines(path):
            try:
                r = json.loads(line)
            except ValueError:
                break  # cut off by a kill
            self.values[r["key"]] = r["value"]

    def get(self, key, compute):
        if key not in self.values:
            self.values[key] = compute()
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "value": self.values[key]}) + "\n")
        return self.values[key]


class Ground:
    """What is decided outside every arm and charged to none: whole proofs of
    plan trees (the window's dependence probes, the orphan checks, the BMB
    truth check) and the Rust oracle. Verdicts are kept by tree digest."""

    def __init__(self, work, hist_dir, bmb, cold):
        self.memo = Memo(os.path.join(work, "memo.jsonl"))
        self.dir = os.path.join(hist_dir, "ground")
        self.bmb = judge.Bmb(bmb, os.path.join(work, "ground-cache"))
        self.cold = cold

    def src(self, tree):
        bcb.sync_tree(tree, os.path.join(self.dir, "bmb"), os.path.join(self.dir, "rust-unused"))
        return os.path.join(self.dir, "bmb", "src")

    def proves(self, tree):
        """Whether the plan's BMB workspace checks and proves (through the
        ground cache)."""
        return self.memo.get("bmb:" + tree.digest(), lambda: self.bmb.proves(self.src(tree)))

    def truth(self, lang, tree, good=None):
        """The truth check of `lang` on a plan tree. bmb: the whole proof
        (without caches when `cold`). rust: the oracle, given that `good`
        passes it."""
        if lang == "rust":
            return self.memo.get("rust:" + tree.digest(), lambda: self.oracle(tree, good))
        if self.cold:
            return self.memo.get("cold:" + tree.digest(), lambda: self.bmb.verify(self.src(tree))[0])
        return self.proves(tree)

    def oracle(self, tree, good):
        """Builds `tree` with an oracle test (`s_NAME`, rtests.strong_cases)
        for every definition of `oracle_targets` and runs those tests."""
        rs = os.path.join(self.dir, "oracle")
        if not os.path.exists(os.path.join(rs, "Cargo.toml")):
            history.write_tree(tree, os.path.join(self.dir, "oracle-bmb-unused"), rs)
        extra, names = {}, []
        for u, name, kind, info in oracle_targets(tree, good):
            extra.setdefault(u, []).append((name, kind, info, None, True))
            names.append(f"m{u}::tests::s_{name}")
        for u in range(tree.n_units):
            bcb.write_if_changed(os.path.join(rs, "src", f"m{u}.rs"), tree.rust(u, (), extra.get(u, ())))
        exe = test_build(rs, cargo_env(rs), {})
        return exe is not None and tests_pass(exe, names, None, {})


# ----------------------------------------------------------------------- arms

class Offer:
    """One commit as an arm meets it: its base on that arm's trunk and the
    commit alone on that base (`theirs`); `result` once it is decided."""

    def __init__(self, k, b, base):
        self.k, self.b, self.base = k, b, base
        self.edits = self.theirs = self.result = self.merged = None


class Arm:
    """One trunk: the head, the heads commits are based on, and the rows."""
    tag = None
    lang = "bmb"

    def __init__(self, ctx):
        self.ctx = ctx
        self.dir = os.path.join(ctx.cell_dir, self.tag.lower())
        self.head = self.good = None
        self.snaps, self.entered, self.live = {}, [], False

    def start(self, tree):
        """The trunk at the initial tree."""
        self.head = self.good = tree
        self.snaps = {0: tree}

    def restore(self, k, row, edits):
        """Replays a row of an earlier run (the trunk's state, no command)."""
        if row["status"] == "accepted":
            self.head, err = apply(self.head, effective(self.snaps[row["base"]], edits))
            assert self.head is not None, f"{self.tag} commit {k}: {err}"
            self.entered.append(k)
            if row.get("truth") is True:
                self.good = self.head
        self.snaps[k] = self.head

    def go_live(self, fresh):
        """Prepares the work directory; `fresh` starts it anew and writes the
        warm-up row (commit 0)."""
        if fresh:
            shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir, exist_ok=True)
        cost = {}
        self.setup(fresh, cost)
        self.live = True
        if fresh:
            self.ctx.emit([{"arm": self.tag, "k": 0, "window": self.ctx.window, "status": "initial",
                            "cost": rounded(cost), "cpu": total(cost, 1), "wall": total(cost, 2)}])

    def setup(self, fresh, cost):
        pass

    def close(self):
        pass

    def prune(self, k):
        for j in [j for j in self.snaps if j < k - self.ctx.window - 1]:
            del self.snaps[j]

    def prepare(self, k, b, edits):
        """The offer of commit k on this trunk; already decided (`orphaned`)
        when the commit alone no longer fits its base here (an earlier commit
        it was written on was sent back). `edits` of the offer are the
        commit's reduced to what it wrote on its base (`effective`)."""
        o = Offer(k, b, self.snaps[b])
        o.theirs, err = apply(o.base, edits)
        if o.theirs is None:
            o.result = {"status": "orphaned", "reason": "does-not-apply", "error": err}
            return o
        o.edits = effective(o.base, edits)
        if len(o.edits) < len(edits):
            o.result = {"status": "orphaned", "reason": "no-effect"}
        elif not self.ctx.ground.proves(o.theirs):
            o.result = {"status": "orphaned", "reason": "does-not-prove"}
        return o

    def truth(self, cand, overlapping):
        """The ground-truth fields of a candidate plan (the head with the
        commit's edits; None when they do not apply)."""
        if cand is None:
            return {"merge": False, "truth": None, "truth_merge": None}
        merge = not overlapping
        t = self.ctx.ground.truth(self.lang, cand, self.good)
        out = {"merge": merge, "truth": t, "truth_merge": t if merge else None}
        if self.lang == "rust":
            out["truth_bmb"] = self.ctx.ground.truth("bmb", cand)
        return out

    def record(self, o, cost=None):
        """The row of the decided offer `o` on the head it met, with its
        ground truth; an accepted commit moves the head."""
        row = {"arm": self.tag, "k": o.k, "window": self.ctx.window, "base": o.b, "stale": o.k - 1 - o.b,
               "behind": sum(1 for j in self.entered if j > o.b), **o.result}
        cand = None
        if row["status"] != "orphaned":
            cand, _ = apply(self.head, o.edits)
            row.update(self.truth(cand, cand is not None and bool(overlap(o.base, self.head, o.theirs))))
        cost = cost or {}
        row.update({"cost": rounded(cost), "cpu": total(cost, 1), "wall": total(cost, 2)})
        if row["status"] == "accepted":
            assert cand is not None, row
            self.head = cand
            self.entered.append(o.k)
            if row["truth"] is True:
                self.good = cand
        self.snaps[o.k] = self.head
        return row


def t_step(bmb, src_o, src_a, src_b, merge, variant, cache):
    """Arm T on one commit: (result fields, cost). `merge` writes the
    definition-level merge and returns its source directory, or is None when
    there is none to build."""
    bmb.take()
    d = judge.decide(bmb, src_o, src_a, src_b, merge or (lambda: None), variant, cache)
    cost = bmb.take()
    v, r = d["verdict"], d["resolve"]
    out = {"status": "accepted" if d["mergeable"] else "sent-back",
           "write_overlap": len(v["ww"]), "conflicts": v[variant]["n_conflicts"],
           "queries": sum(q[0] for q in v["queries"].values()),
           "reproved": r["defs"] if r else 0, "obligations": r["obligations"] if r else 0}
    if d["mergeable"] and merge is None:
        out.update({"status": "sent-back", "reason": "no-merge"})
    elif d["mergeable"]:
        out["how"] = d["how"]
    else:
        out["reason"] = d["reason"]
    return out, cost


def b1(bmb, ws, cache, selected, cost, kind):
    """The B1 command of bench/bcb on workspace `ws` (src, tests, the driver
    of the `selected` tests): (exit code, definitions encoded again, proof
    cache misses, the executable). Tests and the driver are not counted
    among the definitions; the misses are the obligations of all of them
    the solver was asked (None without `--stats`)."""
    stats = os.path.join(ws, "stats.json")
    if os.path.exists(stats):
        os.unlink(stats)
    bcb.write_if_changed(os.path.join(ws, "driver", "bcb_main.bmb"), bcb.driver(selected))
    exe = os.path.join(ws, "bcb_tests")
    code, _, cpu, wall = judge.call([bmb, "build", "--cache", cache, "--stats", stats, os.path.join(ws, "src"),
                                     os.path.join(ws, "tests"), os.path.join(ws, "driver"), "-o", exe])
    judge.add_cost(cost, kind, 1, cpu, wall)
    encoded, misses = 0, None
    if os.path.exists(stats):
        st = json.loads("".join(read_lines(stats)))
        encoded = len([d for d in st["encoded"] if not d.startswith(("t", "bcb_main"))])
        misses = st.get("proof_cache_misses")
    return code, encoded, misses, exe


class TArm(Arm):
    """BMB, by verdict (judge.py). Every accepted commit is also built (the
    B1 command through the arm's kept cache, as F builds), so that the
    trunk has an executable of every head whichever arm took it; its cost
    is in the row (kind `build`), and `proof_cpu` is the row's CPU without
    it. Before the build, the commit alone on its base is proved into the
    arm's cache (kind `seed`), so the build's proofs hit the cache. It is
    charged, as F is charged for proving what a commit wrote in its gate
    and G and Q for running its tests; `seed` on the row repeats its cost
    so that its share can be read. The tests are not run: T's decision is
    the verdict."""
    tag = "T"

    def setup(self, fresh, cost):
        self.bmb = judge.Bmb(self.ctx.bmb, os.path.join(self.dir, "cache"))
        self.ws = os.path.join(self.dir, "ws")
        bcb.sync_tree(self.head, self.ws, self.ws + "-rust-unused")
        bcb.write_tests(self.ws, self.head)
        self.sel = bcb.BmbSelect()
        selected = self.sel.step(self.head, set(range(self.head.n_units)), True)[1]
        if fresh:
            code, _, _, _ = b1(self.ctx.bmb, self.ws, self.bmb.cache, selected, cost, "build")
            if code != 0:
                sys.exit("trunk: the initial BMB tree does not build (arm T)")

    def src(self, name, tree):
        d = os.path.join(self.dir, name)
        bcb.sync_tree(tree, os.path.join(d, "bmb"), os.path.join(d, "rust-unused"))
        return os.path.join(d, "bmb", "src")

    def build(self, o, cand, cost):
        """The build of an accepted candidate: the proof of the commit
        alone on its base into the cache, then B1 on the candidate; both
        charged to `cost`."""
        seed = {}
        ws = os.path.join(self.dir, "seed")
        bcb.sync_tree(o.theirs, ws, ws + "-rust-unused")
        bcb.write_tests(ws, o.theirs)
        code, _, cpu, wall = judge.call([self.ctx.bmb, "verify", "--cache", self.bmb.cache,
                                         os.path.join(ws, "src"), os.path.join(ws, "tests")])
        judge.add_cost(seed, "seed", 1, cpu, wall)
        judge.add_cost(cost, "seed", 1, cpu, wall)
        changed = sorted({e["unit"] for e in o.edits})
        history.write_tree(cand, self.ws, self.ws + "-rust-unused", changed)
        bcb.write_tests(self.ws, cand)
        tests, selected = self.sel.step(cand, changed, False)
        code, encoded, misses, _ = b1(self.ctx.bmb, self.ws, self.bmb.cache, selected, cost, "build")
        return {"built": code == 0, "encoded": encoded, "proof_misses": misses, "tests": len(selected),
                "tests_of": len(tests), "seed": rounded(seed)}

    def offer(self, k, b, edits):
        o = self.prepare(k, b, edits)
        cost = None
        if o.result is None:
            cand, _ = apply(self.head, o.edits)
            merge = (lambda: self.src("m", cand)) if cand is not None else None
            o.result, cost = t_step(self.bmb, self.src("o", o.base), self.src("a", self.head),
                                    self.src("b", o.theirs), merge, self.ctx.variant, self.bmb.cache)
            if o.result["status"] == "accepted":
                o.result.update(self.build(o, cand, cost))
            o.result["proof_cpu"] = round(total(cost, 1) - cost.get("build", [0, 0.0])[1], 4)
        self.ctx.emit([self.record(o, cost)])


class FArm(Arm):
    """BMB, the whole gate at every merge (the B1 command of bench/bcb)."""
    tag = "F"

    def setup(self, fresh, cost):
        self.ws, self.cache = os.path.join(self.dir, "ws"), os.path.join(self.dir, "cache")
        selected = self.reset()
        if fresh:
            ok, reason, _ = self.gate(self.head, selected, cost)
            if not ok:
                sys.exit(f"trunk: the initial BMB tree does not pass the gate ({reason})")

    def reset(self):
        """Brings the workspace and the test selection to the head; returns
        every remaining test."""
        bcb.sync_tree(self.head, self.ws, self.ws + "-rust-unused")
        bcb.write_tests(self.ws, self.head)
        self.sel = bcb.BmbSelect()
        return self.sel.step(self.head, set(range(self.head.n_units)), True)[1]

    def gate(self, tree, selected, cost):
        """The gate on the workspace as written: (passed, reason, definitions
        proved again)."""
        if self.ctx.f_gate == "verify":
            stats = os.path.join(self.ws, "stats.json")
            if os.path.exists(stats):
                os.unlink(stats)
            code, _, cpu, wall = judge.call([self.ctx.bmb, "verify", "--cache", self.cache, "--stats", stats,
                                             os.path.join(self.ws, "src")])
            judge.add_cost(cost, "gate", 1, cpu, wall)
            encoded = 0
            if os.path.exists(stats):
                encoded = len([d for d in json.loads("".join(read_lines(stats)))["encoded"]
                               if not d.startswith(("t", "bcb_main"))])
            return (True, None, encoded) if code == 0 else (False, "gate-failed", encoded)
        code, encoded, _, exe = b1(self.ctx.bmb, self.ws, self.cache, selected, cost, "gate")
        if code != 0:
            return False, "gate-failed", encoded
        code, printed, cpu, wall = judge.call([exe])
        judge.add_cost(cost, "tests", 1, cpu, wall)
        if code != 0 or printed != bcb.expected_output(tree, selected):
            return False, "tests-failed", encoded
        return True, None, encoded

    def offer(self, k, b, edits):
        o = self.prepare(k, b, edits)
        cost = {}
        if o.result is None:
            cand, _ = apply(self.head, o.edits)
            if cand is None or overlap(o.base, self.head, o.theirs):
                o.result = {"status": "sent-back", "reason": "write-overlap"}
            else:
                o.result = self.try_merge(cand, sorted({e["unit"] for e in o.edits}), cost)
        self.ctx.emit([self.record(o, cost)])

    def try_merge(self, cand, changed, cost):
        history.write_tree(cand, self.ws, self.ws + "-rust-unused", changed)
        bcb.write_tests(self.ws, cand)
        tests, selected = self.sel.step(cand, changed, False)
        ok, reason, encoded = self.gate(cand, selected, cost)
        out = {"encoded": encoded, "tests": len(selected), "tests_of": len(tests)}
        if ok:
            return {"status": "accepted", "how": "gate", **out}
        self.reset()
        return {"status": "sent-back", "reason": reason, **out}


class FQArm(FArm):
    """BMB, merge queue: the counterpart of Q. W commits are merged at
    definition level onto the trunk one after another and the batch is gated
    once with F's gate (the B1 command through the arm's kept cache, then the
    remaining tests the R2 rule selects against the trunk's head). A failing
    batch is split in halves and each half settled in turn, as Q does: a
    candidate that already failed in the batch is not built again, a batch
    closes early when the next commit's base is still queued, and the batch's
    cost is on its last row. A commit whose definition-level merge onto the
    batch so far does not exist (write sets overlap) is sent back
    (`write-overlap`), as by F."""
    tag = "FQ"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.batch = ctx.window
        self.pending, self.failed, self.tip = [], {}, None
        self.gates = self.tests = self.encoded = 0

    def setup(self, fresh, cost):
        super().setup(fresh, cost)
        self.tip = self.head

    def offer(self, k, b, edits):
        if self.pending and b >= self.pending[0].k:
            self.settle()  # its base is a commit still in the queue: that batch closes first
        self.pending.append(self.prepare(k, b, edits))
        waiting = sum(1 for o in self.pending if o.result is None)
        if waiting >= self.batch or waiting == 0:  # a full batch, or only orphans (no batch is open)
            self.settle()

    def close(self):
        self.settle()

    def settle(self):
        """Decides the queued commits and writes their rows (in commit order;
        the batch's cost is on its last row)."""
        items, self.pending = self.pending, []
        if not items:
            return
        cost, self.failed, self.gates, self.tests, self.encoded = {}, {}, 0, 0, 0
        self.resolve([o for o in items if o.result is None], cost)
        span = [items[0].k, items[-1].k]
        rows = [{**self.record(o), "batch": span} for o in items]
        assert self.head.digest() == self.tip.digest(), f"FQ batch {span}: the rows do not give the trunk"
        rows[-1].update({"cost": rounded(cost), "cpu": total(cost, 1), "wall": total(cost, 2),
                         "gates": self.gates, "tests": self.tests, "encoded": self.encoded})
        self.ctx.emit(rows)

    def resolve(self, items, cost):
        """Puts `items` (in commit order) on the trunk or sends them back:
        merged at definition level onto the trunk, gated once, a failing
        candidate bisected."""
        cand, kept = self.compose(items)
        if kept:
            self.bisect(cand, kept, cost)

    def compose(self, items):
        """Merges `items` one after another onto the trunk: (the candidate,
        the items in it). An item without a definition-level merge onto the
        candidate so far is sent back."""
        cur, kept = self.tip, []
        for o in items:
            cand, _ = apply(cur, o.edits)
            if cand is None or overlap(o.base, cur, o.theirs):
                o.result = {"status": "sent-back", "reason": "write-overlap"}
                continue
            cur = cand
            kept.append(o)
        return cur, kept

    def gate_candidate(self, cand, kept, cost):
        """F's gate on candidate `cand` (the trunk with `kept`); the test
        selection is taken against the trunk and set back to it on a failure."""
        bcb.sync_tree(cand, self.ws, self.ws + "-rust-unused")
        bcb.write_tests(self.ws, cand)
        changed = {e["unit"] for o in kept for e in o.edits}
        _, selected = self.sel.step(cand, changed, False)
        ok, reason, encoded = self.gate(cand, selected, cost)
        self.gates += 1
        self.tests += len(selected)
        self.encoded += encoded
        if not ok:
            self.sel = bcb.BmbSelect()
            self.sel.step(self.tip, set(range(self.tip.n_units)), True)
        return ok, reason

    def bisect(self, cand, kept, cost):
        """Gates the candidate that holds `kept`; on a failure a single item
        is sent back and several are split. A candidate that already failed
        in this batch is not built again."""
        key = cand.digest()
        if key not in self.failed:
            ok, reason = self.gate_candidate(cand, kept, cost)
            if ok:
                self.tip = cand
                for o in kept:
                    o.result = {"status": "accepted", "how": "gate" if self.batch == 1 else "batch"}
                return
            self.failed[key] = reason
        if len(kept) == 1:
            kept[0].result = {"status": "sent-back", "reason": self.failed[key]}
            return
        mid = len(kept) // 2
        self.resolve(kept[:mid], cost)
        self.resolve(kept[mid:], cost)


class RustArm(Arm):
    """Rust: text merge, build, the tests the R2 rule selects. `batch` commits
    are merged and tested together (G: 1; Q: the window) and a failing batch
    is bisected."""
    lang = "rust"

    def __init__(self, ctx, tag, batch):
        self.tag, self.batch = tag, batch
        super().__init__(ctx)
        self.pending, self.failed, self.tip = [], {}, None
        self.gates = self.tests = 0

    def setup(self, fresh, cost):
        self.ws = RustWs(os.path.join(self.dir, "ws"))
        self.ws.start(self.head, fresh, cost)
        self.tip = self.head

    def offer(self, k, b, edits):
        if self.pending and b >= self.pending[0].k:
            self.settle()  # its base is a commit still in the queue: that batch closes first
        self.pending.append(self.prepare(k, b, edits))
        waiting = sum(1 for o in self.pending if o.result is None)
        if waiting >= self.batch or waiting == 0:  # a full batch, or only orphans (no batch is open)
            self.settle()

    def close(self):
        self.settle()

    def settle(self):
        """Decides the queued commits and writes their rows (in commit order;
        the batch's cost is on its last row)."""
        items, self.pending = self.pending, []
        if not items:
            return
        cost, self.failed, self.gates, self.tests = {}, {}, 0, 0
        self.resolve([o for o in items if o.result is None], cost)
        span = [items[0].k, items[-1].k]
        rows = [{**self.record(o), "batch": span} for o in items]
        assert self.head.digest() == self.tip.digest(), f"{self.tag} batch {span}: the rows do not give the trunk"
        self.tip = self.head
        rows[-1].update({"cost": rounded(cost), "cpu": total(cost, 1), "wall": total(cost, 2),
                         "gates": self.gates, "tests": self.tests})
        self.ctx.emit(rows)

    def resolve(self, items, cost):
        """Puts `items` (in commit order) on the trunk or sends them back:
        they are composed by text merge, the composition is gated once, and a
        failing one is bisected."""
        while items:
            cand, kept, items = self.compose(items, cost)
            if kept:
                self.bisect(cand, kept, cost)
            elif items:
                self.odd(items.pop(0), cost)

    def compose(self, items, cost):
        """Merges `items` one after another onto the trunk: (the candidate
        plan, the items in it, the items left). A text conflict sends an item
        back. It stops before an item whose clean merge is not the text of a
        plan (`odd` takes it when it is the first)."""
        cur, texts, kept = self.tip, rust_texts(self.tip), []
        for i, o in enumerate(items):
            merged, conflicts = text_merge(rust_texts(o.base), texts, rust_texts(o.theirs),
                                           os.path.join(self.dir, "merge"), cost)
            if conflicts:
                o.result = {"status": "sent-back", "reason": "text-conflict", "text_conflicts": conflicts}
                continue
            cand, _ = apply(cur, o.edits)
            if cand is None or rust_texts(cand) != merged:
                o.merged = merged
                return cur, kept, items[i:]
            cur, texts = cand, merged
            kept.append(o)
        return cur, kept, []

    def gate(self, texts, cost):
        ok, reason, n = self.ws.gate(texts, cost)
        self.gates += 1
        self.tests += n
        return ok, reason

    def bisect(self, cand, kept, cost):
        """Gates the candidate that holds `kept`; on a failure a single item
        is sent back and several are split. A candidate that already failed
        in this batch is not built again."""
        key = cand.digest()
        if key not in self.failed:
            ok, reason = self.gate(rust_texts(cand), cost)
            if ok:
                self.ws.accept()
                self.tip = cand
                for o in kept:
                    o.result = {"status": "accepted", "how": "tests" if self.batch == 1 else "batch"}
                return
            self.failed[key] = reason
        if len(kept) == 1:
            kept[0].result = {"status": "sent-back", "reason": self.failed[key]}
            return
        mid = len(kept) // 2
        self.resolve(kept[:mid], cost)
        self.resolve(kept[mid:], cost)

    def odd(self, o, cost):
        """A clean text merge that is not the text of a plan: gated alone. A
        failure sends it back; one that passes cannot be followed by this
        harness and is skipped (it does not enter)."""
        ok, reason = self.gate(o.merged, cost)
        if ok:
            self.ws.revert()
            o.result = {"status": "skipped", "reason": "merge-not-a-plan"}
        else:
            o.result = {"status": "sent-back", "reason": reason}


# ------------------------------------------------------------------ the runs

class Ctx:
    """What the arms of one run share."""

    def __init__(self, work, name, window, bmb, variant="world", f_gate="build", cold=False):
        self.work, self.window, self.bmb = work, window, bmb
        self.variant, self.f_gate = variant, f_gate
        hist_dir = os.path.join(work, name)
        self.cell_dir = os.path.join(hist_dir, f"w{window}")
        self.ground = Ground(work, hist_dir, bmb, cold)
        self.out = None

    def emit(self, rows):
        self.out.write("".join(json.dumps(r) + "\n" for r in rows))
        self.out.flush()


def make_arm(name, ctx):
    if name == "t":
        return TArm(ctx)
    if name == "f":
        return FArm(ctx)
    if name == "fq":
        return FQArm(ctx)
    if name == "g":
        return RustArm(ctx, "G", 1)
    if name == "q":
        return RustArm(ctx, "Q", ctx.window)
    sys.exit(f"trunk: unknown arm {name}")


def pin_compiler(work):
    """The compiler copied to WORK/bin/bmb on the first run; every run uses
    that copy, so rebuilding the compiler cannot change a measurement halfway."""
    pin = os.path.join(work, "bin", "bmb")
    if not os.path.exists(pin):
        if not os.path.exists(bcb.BMB):
            sys.exit(f"trunk: no compiler at {bcb.BMB} (set $BMB)")
        os.makedirs(os.path.dirname(pin), exist_ok=True)
        shutil.copy2(bcb.BMB, pin)
    bcb.BMB = pin
    return pin


def harness_state():
    """`frozen` when MANIFEST records the harness files as they are, `not
    frozen` when it records none, `differs` otherwise."""
    lines = manifest_recorded()
    got = [lines.get(f) for f in HARNESS]
    if not any(got):
        return "not frozen"
    return "frozen" if got == [bcb.sha(os.path.join(HERE, f)) for f in HARNESS] else "differs"


def header_row(mode, name, history_sha, args, **more):
    """The header line of a result file: what was run, where and with what."""
    machine = {**bcb.machine(), **lang_bmb.stamp(), "history_sha": history_sha, "harness": harness_state(),
               "trunk_manifest": bcb.sha(os.path.join(HERE, "MANIFEST"))}
    return {"header": True, "bench": "trunk", "mode": mode, "history": name, "window": args.window,
            "arms": args.arms.upper().split(","), "variant": args.variant, "f_gate": args.f_gate,
            "truth": args.truth, "machine": machine, **more}


def read_rows(path):
    """(header lines, rows) of a result file. A line cut off by a kill, and
    what follows it, is dropped."""
    heads, rows = [], []
    for line in read_lines(path):
        try:
            r = json.loads(line)
        except ValueError:
            break
        (heads if r.get("header") else rows).append(r)
    return heads, rows


def complete(rows):
    """The rows without a batch (of one arm) that was cut off before its last
    row: a batch is on the trunk only as a whole."""
    ends = {(r["arm"], r["k"]) for r in rows}
    return [r for r in rows if "batch" not in r or (r["arm"], r["batch"][1]) in ends]


def resume(path, head, key="k"):
    """{arm: {key: row}} of what `path` already has, after checking that it
    is the same measurement as `head`; the file is rewritten without cut-off
    lines and batches."""
    heads, rows = read_rows(path)
    rows = complete(rows)
    same = ("mode", "history", "window", "variant", "f_gate", "truth")
    for h in heads:
        if any(h[f] != head[f] for f in same) or any(h["machine"][f] != head["machine"][f]
                                                    for f in ("history_sha", "bmb_sha")):
            sys.exit(f"trunk: {path} holds another measurement (history, window, options or compiler differ)")
    if heads or rows:
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in heads + rows))
    done = {}
    for r in rows:
        done.setdefault(r["arm"], {})[r[key]] = r
    return done


def run(args):
    if args.window < 1:
        sys.exit("trunk: --window is at least 1")
    header, commits = history.load(args.history)
    name = os.path.basename(args.history)
    os.makedirs(args.work, exist_ok=True)
    ctx = Ctx(args.work, name, args.window, pin_compiler(args.work), args.variant, args.f_gate,
              args.truth == "cold")
    head = header_row("run", name, bcb.sha(args.history), args, profile=header["profile"], defs=header["defs"],
                      commits=header["commits"], upto=args.upto)
    done = resume(args.out, head)
    arms = [make_arm(a, ctx) for a in args.arms.split(",")]
    for arm in arms:
        ks = sorted(done.get(arm.tag, {}))
        assert ks == list(range(len(ks))), f"{args.out}: arm {arm.tag} has gaps"
    head["from"] = {arm.tag: len(done.get(arm.tag, {})) for arm in arms}
    seq = {}

    def alone(k, b):
        edits = commits[k - 1]["edits"]
        t, _ = apply(seq[b], edits)
        return t is not None and len(effective(seq[b], edits)) == len(edits) and ctx.ground.proves(t)

    with open(args.out, "a", encoding="utf-8") as out:
        ctx.out = out
        ctx.emit([head])
        for k, tree, _ in history.replay(header, commits, args.upto):
            seq[k] = copy.deepcopy(tree)
            seq.pop(k - args.window - 2, None)
            edits = commits[k - 1]["edits"] if k else None
            base = None
            for arm in arms:
                row = done.get(arm.tag, {}).get(k)
                if k == 0:
                    arm.start(seq[0])
                    if row is None:
                        arm.go_live(True)
                elif row is not None:
                    arm.restore(k, row, edits)
                    arm.prune(k)
                else:
                    if not arm.live:
                        arm.go_live(False)
                    if base is None:
                        base = base_index(k, args.window, alone)
                    arm.offer(k, base, edits)
                    arm.prune(k)
        for arm in arms:
            if arm.live:
                arm.close()


# ---------------------------------------------------------------------- pairs

def pair_texts(tree):
    return {u: tree.text(u) for u in range(len(tree.units))}


def write_texts(texts, d):
    """Unit texts as a BMB source directory D/src; returns it."""
    src = os.path.join(d, "src")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(src)
    for u, text in texts.items():
        with open(os.path.join(src, f"m{u}.bmb"), "w", encoding="utf-8") as f:
            f.write(text)
    return src


def pair_rows(pair, bg, d, ground, bmb, variant, arms):
    """The rows of one pair as a two-commit trunk: A enters the base's trunk
    as written (nothing lies between), then B, written against the base,
    meets a head one commit ahead. The rows are B's."""
    base, a, b, m = semantic.trees(bg, pair)
    src = {n: t.write(os.path.join(d, n)) for n, t in (("o", base), ("a", a), ("b", b))}
    common = {"k": pair["k"], "family": pair["family"], "window": 1, "merge": m is not None}
    bad = [n for n in "oab" if not ground.proves(src[n])]
    if bad:
        return [{"arm": x, **common, "status": "skipped", "reason": "invalid-pair", "invalid": bad,
                 "truth": None, "truth_merge": None, "cost": {}, "cpu": 0.0, "wall": 0.0} for x in arms]
    proves = ground.proves(m.write(os.path.join(d, "m"))) if m else None
    rows = []
    if "T" in arms:
        merge = (lambda: m.write(os.path.join(d, "m"))) if m else None
        result, cost = t_step(bmb, src["o"], src["a"], src["b"], merge, variant, bmb.cache)
        rows.append({"arm": "T", **common, **result, "truth": proves, "truth_merge": proves, "cost": cost,
                     "cpu": total(cost, 1), "wall": total(cost, 2)})
    if "G" in arms:
        cost = {}
        merged, conflicts = text_merge(pair_texts(base), pair_texts(a), pair_texts(b), os.path.join(d, "merge"), cost)
        if conflicts:
            result = {"status": "sent-back", "reason": "text-conflict", "text_conflicts": conflicts, "truth": None}
        else:
            result = {"status": "accepted", "how": "text-merge",
                      "truth": ground.proves(write_texts(merged, os.path.join(d, "t")))}
        rows.append({"arm": "G", **common, **result, "truth_merge": proves, "cost": rounded(cost),
                     "cpu": total(cost, 1), "wall": total(cost, 2)})
    return rows


def pairs(args):
    header, prs, got = semantic.frozen()
    if got != semantic.recorded_sha():
        sys.exit("trunk pairs: the generated pair set differs from MANIFEST; refusing to run")
    os.makedirs(args.work, exist_ok=True)
    path = pin_compiler(args.work)
    d = os.path.join(args.work, "pairs")
    args.window, args.arms, args.f_gate, args.truth = 1, "t,g", "none", "cache"
    head = header_row("pairs", semantic.frozen_name(), got, args, defs=header["defs"], pairs=len(prs),
                      limit=args.limit)
    done = resume(args.out, head)
    ground = judge.Bmb(path, os.path.join(args.work, "ground-cache"))
    bmb = judge.Bmb(path, os.path.join(d, "t-cache"))
    bg = semantic.background(header["defs"])
    with open(args.out, "a", encoding="utf-8") as out:
        out.write(json.dumps(head) + "\n")
        for pair in prs[:args.limit]:
            arms = [x for x in ("T", "G") if pair["k"] not in done.get(x, {})]
            if not arms:
                continue
            out.write("".join(json.dumps(r) + "\n" for r in pair_rows(pair, bg, d, ground, bmb, args.variant, arms)))
            out.flush()


# ------------------------------------------------------------------- manifest

def manifest_recorded():
    return dict(reversed(x.split("  ", 1)) for x in read_lines(os.path.join(HERE, "MANIFEST")) if x.strip())


def manifest(args):
    """Checks MANIFEST (the pair set; the harness files when it records
    them), or with --write records everything as it is (the freeze)."""
    got = {f: bcb.sha(os.path.join(HERE, f)) for f in HARNESS}
    got[semantic.frozen_name()] = semantic.frozen()[2]
    if args.write:
        with open(os.path.join(HERE, "MANIFEST"), "w") as f:
            f.write("".join(f"{h}  {name}\n" for name, h in got.items()))
        print("MANIFEST written")
        return 0
    recorded = manifest_recorded()
    bad = [name for name, h in recorded.items() if got.get(name) != h]
    if semantic.frozen_name() not in recorded:
        bad.append(semantic.frozen_name())
    if bad:
        print("trunk: frozen inputs differ from MANIFEST: " + ", ".join(bad), file=sys.stderr)
        return 1
    print(f"MANIFEST ok (harness: {harness_state()})")
    return 0


# ---------------------------------------------------------------------- table

def load(paths):
    """{(mode, history, window): (header, {arm: rows})} of result files."""
    cells = {}
    for p in paths:
        heads, rows = read_rows(p)
        if not heads:
            sys.exit(f"trunk: {p} has no header line")
        h = heads[0]
        head, by_arm = cells.setdefault((h["mode"], h["history"], h["window"]), (h, {}))
        for r in rows:
            by_arm.setdefault(r["arm"], []).append(r)
    for (_, name, window), (_, by_arm) in cells.items():
        for arm, rows in by_arm.items():
            keys = [r["k"] for r in rows]
            if len(keys) != len(set(keys)):
                sys.exit(f"trunk: {name} window {window} arm {arm}: a commit is there twice")
    return cells


def tally(rows):
    """The counts and sums of one arm in one cell. An integration failure is
    an accepted commit whose tree fails the truth check; a false send-back a
    commit sent back whose definition-level merge passes it."""
    def n(f):
        return sum(1 for r in rows if f(r))
    sent = [r for r in rows if r["status"] == "sent-back"]
    conflicts = [r for r in sent if r.get("reason") == "text-conflict"]
    return {"commits": n(lambda r: r["status"] != "initial"),
            "accepted": n(lambda r: r["status"] == "accepted"),
            "sent_back": len(sent),
            "false_sent_back": sum(1 for r in sent if r.get("truth_merge") is True),
            "failures": n(lambda r: r["status"] == "accepted" and r.get("truth") is not True),
            "failing": n(lambda r: r["status"] in ("accepted", "sent-back") and r.get("truth_merge") is not True),
            "orphaned": n(lambda r: r["status"] == "orphaned"),
            "skipped": n(lambda r: r["status"] == "skipped"),
            "independent": n(lambda r: r.get("how") == "independent"),
            "text_conflicts": len(conflicts),
            "false_text_conflicts": sum(1 for r in conflicts if r.get("truth_merge") is True),
            "cpu": sum(r["cpu"] for r in rows if r["status"] != "initial"),
            "proof_cpu": sum(r.get("proof_cpu", r["cpu"]) for r in rows if r["status"] != "initial"),
            "initial_cpu": sum(r["cpu"] for r in rows if r["status"] == "initial")}


def offered(t):
    return t["accepted"] + t["sent_back"]


def rust_arm(cell):
    """The Rust arm a cell is compared with: the cheaper of G and Q."""
    have = [a for a in ("G", "Q") if a in cell]
    return min(have, key=lambda a: cell[a]["cpu"]) if have else None


def band(ratio):
    """A cost ratio T / other read against the host band."""
    if BAND[0] <= ratio <= BAND[1]:
        return "cannot be judged (host variation)"
    return "T cheaper" if ratio < BAND[0] else "T dearer"


def share(n, of):
    return n / of if of else 0.0


def label(key):
    return f"{key[0]} W={key[1]}"


def line_failures(cells, pair_cell):
    """Line 1: no integration failure on T; no failing pair let in."""
    ts = [c["T"] for c in cells.values() if "T" in c]
    if not ts and not (pair_cell and "T" in pair_cell):
        return "1. H-TRUNK, first clause (no integration failure): no rows of arm T."
    n = sum(t["failures"] for t in ts)
    out = f"1. H-TRUNK, first clause (no integration failure): T let in {n} failing commits over {len(ts)} cells"
    bad = n > 0
    if pair_cell and "T" in pair_cell:
        p = pair_cell["T"]
        out += f"; pair set: T let in {p['failures']} of {p['failing']} pairs whose merge fails the truth check"
        bad = bad or p["failures"] > 0
    else:
        out += "; pair set: not run"
    return out + (" - REFUTED." if bad else " - not refuted.")


def line_gate(cells):
    """Line 2: T against the whole gate at every merge (F), cell by cell."""
    both = {k: c for k, c in cells.items() if "T" in c and "F" in c}
    if not both:
        return ["2. H-TRUNK, second clause (cost against F): no cell has both T and F."]
    refuted = [k for k, c in both.items() if c["T"]["cpu"] >= c["F"]["cpu"]]
    out = [f"2. H-TRUNK, second clause (C_T >= C_F refutes a cell): {len(refuted)} of {len(both)} cells refuted - "
           + ("REFUTED (a majority)." if 2 * len(refuted) > len(both) else "not refuted.")]
    for k, c in sorted(both.items()):
        out.append(f"   - {label(k)}: C_T {c['T']['cpu']:.1f}s (proof only {c['T']['proof_cpu']:.1f}s), "
                   f"C_F {c['F']['cpu']:.1f}s"
                   + (" (refuted)" if k in refuted else ""))
    return out


def line_rust(cells):
    """Line 3: T against the cheaper Rust arm, with the host band."""
    out = []
    for k, c in sorted(cells.items()):
        r = rust_arm(c)
        if "T" not in c or r is None or not c[r]["cpu"]:
            continue
        ratio = c["T"]["cpu"] / c[r]["cpu"]
        fail = "T <= Rust holds" if c["T"]["failures"] <= c[r]["failures"] else "T <= Rust FAILS"
        out.append(f"   - {label(k)}: C_T/C_{r} = {ratio:.3f}: {band(ratio)} (proof only "
                   f"{c['T']['proof_cpu'] / c[r]['cpu']:.3f}, not a verdict); integration failures "
                   f"T {c['T']['failures']}, {r} {c[r]['failures']}: {fail}")
    head = "3. ADR-0154 comparison (T against the cheaper of G and Q; 0.9 to 1.1 cannot be judged):"
    return [head] + out if out else [head + " no cell has T and a Rust arm."]


def bmb_arm(cell):
    """The cheapest BMB arm of a cell (of T, F and FQ), by cumulative CPU."""
    have = [a for a in ("T", "F", "FQ") if a in cell]
    return min(have, key=lambda a: cell[a]["cpu"]) if have else None


def line_best(cells):
    """Proposed, not registered: the cheapest BMB arm (T, F, FQ) against the
    cheapest Rust arm (G, Q), with the host band, and their integration
    failures. The registered line 3 stays as it is while the verdict lines
    are under revision."""
    out = []
    for k, c in sorted(cells.items()):
        b, r = bmb_arm(c), rust_arm(c)
        if b is None or r is None or not c[r]["cpu"]:
            continue
        ratio = c[b]["cpu"] / c[r]["cpu"]
        verdict = band(ratio).replace("T ", "BMB ")
        fail = "BMB <= Rust holds" if c[b]["failures"] <= c[r]["failures"] else "BMB <= Rust FAILS"
        out.append(f"   - {label(k)}: C_{b}/C_{r} = {ratio:.3f}: {verdict}; integration failures "
                   f"{b} {c[b]['failures']}, {r} {c[r]['failures']}: {fail}")
    head = ("3b. Proposed, not registered: the best BMB arm (cheapest of T, F, FQ) against the best Rust arm "
            "(cheapest of G, Q):")
    return [head] + out if out else [head + " no cell has a BMB arm and a Rust arm."]


def line_send_backs(cells):
    """Line 4: the false share of T's send-backs against the false share of
    G's text conflicts."""
    ts = [c["T"] for c in cells.values() if "T" in c and "G" in c]
    gs = [c["G"] for c in cells.values() if "T" in c and "G" in c]
    if not ts:
        return "4. Send-backs: no cell has both T and G."
    tf, tn = sum(t["false_sent_back"] for t in ts), sum(t["sent_back"] for t in ts)
    gf, gn = sum(g["false_text_conflicts"] for g in gs), sum(g["text_conflicts"] for g in gs)
    worse = share(tf, tn) > share(gf, gn)
    return (f"4. Send-backs: T false {tf} of {tn} sent back ({share(tf, tn):.3f}); G false {gf} of {gn} text "
            f"conflicts ({share(gf, gn):.3f}) - "
            + ("T is at a disadvantage in the model layer (to be judged there)." if worse
               else "no disadvantage of T registered."))


def line_model(cells):
    """Line 5: the model layer opens when some cell separates the arms."""
    apart, n = [], 0
    for k, c in sorted(cells.items()):
        r = rust_arm(c)
        if "T" not in c or r is None:
            continue
        n += 1
        if (c["T"]["sent_back"], c["T"]["failures"]) != (c[r]["sent_back"], c[r]["failures"]):
            apart.append(f"{label(k)} (T {c['T']['sent_back']}/{c['T']['failures']}, "
                         f"{r} {c[r]['sent_back']}/{c[r]['failures']})")
    if not n:
        return "5. Model layer: no cell has T and a Rust arm."
    if not apart:
        return "5. Model layer: not opened; no event separated the two arms (send-backs and integration failures equal in every cell)."
    return "5. Model layer: to be opened; send-backs/integration failures differ in " + ", ".join(apart) + "."


def verdicts(cells, pair_cell=None):
    """The registered verdict lines over `cells` ({(history, window): {arm:
    tally}}) and the pair set's tallies ({arm: tally} or None)."""
    return ([line_failures(cells, pair_cell)] + line_gate(cells) + line_rust(cells) + line_best(cells)
            + [line_send_backs(cells), line_model(cells)])


def is_registered(head):
    return (head["mode"] == "run" and head["history"] in REGISTERED and head.get("upto") is None
            and head["window"] in WINDOWS and head["variant"] == "world" and head["f_gate"] == "build")


def table(paths):
    loaded = load(paths)
    lines = ["| History | N | W | Arm | Commits | Offered | Accepted | Sent back (false) | Integration failures | "
             "Orphaned | Skipped | CPU | Proof-only CPU | Warm-up CPU | Accepted by verdict alone |",
             "| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    cells, registered, pair_cell, notes = {}, {}, None, []
    for (mode, name, window), (head, by_arm) in sorted(loaded.items()):
        cell = {arm: tally(rows) for arm, rows in by_arm.items()}
        if mode == "pairs":
            pair_cell = cell
        else:
            cells[(name, window)] = cell
            if is_registered(head):
                registered[(name, window)] = cell
        if head["machine"].get("dirty") or head["machine"].get("harness") != "frozen":
            notes.append(f"- {name} W={window}: harness {head['machine'].get('harness')}"
                         + (", uncommitted changes" if head["machine"].get("dirty") else "") + ": not a registered run.")
        for arm in ("T", "F", "FQ", "G", "Q"):
            if arm not in cell:
                continue
            t = cell[arm]
            alone = f"{t['independent']} ({share(t['independent'], offered(t)):.3f})" if arm == "T" else ""
            proof = f"{t['proof_cpu']:.1f}s" if arm == "T" else ""
            lines.append(f"| {name} | {head.get('defs', '')} | {window} | {arm} | {t['commits']} | {offered(t)} | "
                         f"{t['accepted']} | {t['sent_back']} ({t['false_sent_back']}) | {t['failures']} | "
                         f"{t['orphaned']} | {t['skipped']} | {t['cpu']:.1f}s | {proof} | {t['initial_cpu']:.1f}s | {alone} |")
    use = registered or cells
    title = "Verdict lines (registered cells):" if registered else \
        "Verdict lines over cells that are NOT the registered ones (not a verdict):"
    return "\n".join(lines + ["", title, ""] + verdicts(use, pair_cell) + ([""] + notes if notes else [])) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("history")
    r.add_argument("--work", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--window", type=int, required=True, help="staleness W: commits between a commit's base and its entry")
    r.add_argument("--arms", default=",".join(ARMS))
    r.add_argument("--upto", type=int)
    r.add_argument("--f-gate", choices=("build", "verify"), default="build",
                   help="arm F's gate: the B1 command (proof, executable, remaining tests) or the proof alone")
    r.add_argument("--truth", choices=("cache", "cold"), default="cache",
                   help="the BMB truth check: through the ground cache, or without caches")
    pr = sub.add_parser("pairs")
    pr.add_argument("--work", required=True)
    pr.add_argument("--out", required=True)
    pr.add_argument("--limit", type=int)
    for x in (r, pr):
        x.add_argument("--variant", choices=judge.VARIANTS, default="world", help="arm T's exemption rule (judge.py)")
    m = sub.add_parser("manifest")
    m.add_argument("--write", action="store_true")
    t = sub.add_parser("table")
    t.add_argument("results", nargs="+")
    args = p.parse_args(argv)
    if args.cmd == "run":
        if any(a not in ALL_ARMS for a in args.arms.split(",")):
            p.error(f"--arms: of {','.join(ALL_ARMS)}")
        run(args)
    elif args.cmd == "pairs":
        pairs(args)
    elif args.cmd == "manifest":
        sys.exit(manifest(args))
    else:
        sys.stdout.write(table(args.results))


if __name__ == "__main__":
    main()
