#!/usr/bin/env python3
"""The commutation verdict of ADR-0065 over three versions of a program: the
base O and two edits A and B made on it, each a source directory. Used by
`trunk.py` (arm T).

Everything comes from the compiler; nothing here proves the merge.

  write set   the definitions and types whose own row changed (`bmb reads`:
              `self`, the qualified text with references by path; types by
              their declaration).
  read set    `bmb reads`: each definition's proof key as rows (own text,
              callee contracts, revealed spec fn texts, declarations, types).
              An edit X re-proves the definitions whose rows changed between
              O and X, except those whose only changes are callee contracts
              that are refinements for them (judged with their own
              `#[uses]`); the edit's read set is the rows of those.
  conflict    the two write sets overlap, or a definition one side re-proves
              reads a row the other side changed and that row is not exempt.
  exemption   only a `callee` row (an executable callee's contract) can be
              exempt: the change O -> X of that callee is a refinement for
              the reading proof. Variants:
                none     no exemption (every contract change read is a
                         conflict); no query is asked
                world    `bmb weaken --readers`: the change is a refinement
                         under the reader's `#[uses]`, and no spec fn the
                         query revealed (that the two contracts reach through
                         revealed bodies) was written by the reader's side:
                         the query ran on O's bodies, the reader's proof sees
                         its own side's
              `undecided` and missing rows count as conflicts.

`resolve` (ADR-0065 decision 4) finishes the verdict of a pair judged
conflicting when the two write sets do not overlap: it checks the merge M
and proves in it only the conflict readers (the definitions whose read rows
the other side changed without exemption, that M still has) with `bmb
verify --def`. Every other definition of M keeps a proof by the relation: its
rows in M are one side's, or the other side's changes to them are exempt for
it. The pair is mergeable when that re-proof passes.

`decide` is `judge` finished by `resolve` for one variant.

Cost: `Bmb` accumulates, per kind of call, the number of calls, the CPU time
(user + sys of the command and everything it waited for, `wait4`) and the
wall time; `take` hands them out.
"""
import json
import os
import subprocess
import tempfile
import time

VARIANTS = ("none", "world")
QUERYING = ("world",)  # the variants that ask `bmb weaken --readers`
EXEMPT = ("same", "refined", "compatible")


def jsonl(text):
    return [json.loads(x) for x in text.splitlines() if x.strip().startswith("{")]


def call(cmd, cwd=None, env=None):
    """Runs cmd; returns (exit code, stdout, cpu seconds, wall seconds). The
    CPU is the child's with everything it waited for (`wait4`), as
    bench/bcb/bcb.py measures it; unlike that one, a failing command is
    returned, not fatal."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = time.monotonic()
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=err, stdin=subprocess.DEVNULL)
        _, status, usage = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - start
        out.seek(0)
        data = out.read().decode(errors="replace")
    return p.returncode, data, usage.ru_utime + usage.ru_stime, wall


def add_cost(total, kind, n, cpu, wall):
    """Adds (calls, cpu, wall) of `kind` to the cost dictionary `total`."""
    c = total.setdefault(kind, [0, 0.0, 0.0])
    c[0] += n
    c[1] += cpu
    c[2] += wall


class Bmb:
    """The compiler, with cost accounting per kind of call."""

    def __init__(self, path, cache):
        self.path, self.cache = path, cache
        self.cost = {}

    def run(self, kind, *args):
        code, out, cpu, wall = call([self.path, *args])
        add_cost(self.cost, kind, 1, cpu, wall)
        return code, out

    def take(self):
        """The costs since the last call: {kind: [calls, cpu seconds, wall seconds]}."""
        out, self.cost = self.cost, {}
        return {k: [n, round(c, 4), round(w, 4)] for k, (n, c, w) in out.items()}

    def proves(self, src, kind="verify"):
        """Whether the whole program proves, through the incremental cache."""
        return self.run(kind, "verify", "--cache", self.cache, src)[0] == 0

    def verify(self, src, defs=None, kind="verify_cold", cache=None):
        """`bmb verify` without caches (or through `cache`), of the whole
        program or (`defs`) of those definitions alone: (proved, definitions
        proved, obligations)."""
        args = [a for d in sorted(defs or ()) for a in ("--def", d)]
        if cache:
            args = ["--cache", cache] + args
        code, out = self.run(kind, "verify", *args, src)
        if code == 2:
            raise RuntimeError(f"bmb verify {args} {src}: {out[:400]}")
        st = [j for j in jsonl(out) if "status" in j]
        return code == 0, len(st), sum(j["obligations"] for j in st)

    def checks(self, src, kind="check"):
        return self.run(kind, "check", src)[0] == 0

    def reads(self, src):
        code, out = self.run("reads", "reads", src)
        if code != 0:
            raise RuntimeError(f"bmb reads {src}: {out[:400]}")
        return Version(jsonl(out))

    def weaken_readers(self, old, new, asks):
        """`bmb weaken --readers`: {(def, uses): (verdict, revealed)}, obligations."""
        if not asks:
            return {}, 0
        asks = sorted(asks, key=lambda a: (a[0], sorted(a[1])))
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            for d, uses in asks:
                f.write(json.dumps({"def": d, "uses": sorted(uses)}) + "\n")
            path = f.name
        try:
            _, out = self.run("weaken_reader", "weaken", "--readers", path, old, new)
        finally:
            os.unlink(path)
        rows = [r for r in jsonl(out) if "verdict" in r]
        if len(rows) != len(asks):
            raise RuntimeError(f"bmb weaken --readers: {len(rows)} rows for {len(asks)} readers: {out[:400]}")
        q = next((r["queries"] for r in jsonl(out) if r.get("summary")), 0)
        return {a: (r["verdict"], frozenset(r["revealed"])) for a, r in zip(asks, rows)}, q


class Version:
    """`bmb reads` of one version."""

    def __init__(self, rows):
        self.defs, self.types = {}, {}
        for r in rows:
            if "type" in r:
                self.types[r["type"]] = r["digest"]
            elif "def" in r:
                r["rows"] = {(x["kind"], x["path"]): x["digest"] for x in r["reads"]}
                r["uses"] = frozenset(r["uses"])
                self.defs[r["def"]] = r

    def value(self, kind, path):
        """What a reader's row (kind, path) holds in this version; None when
        the definition or type is not there."""
        d = self.defs.get(path)
        if kind == "type":
            return self.types.get(path)
        if d is None:
            return None
        if kind in ("self", "spec", "invariant"):
            return d["rows"][("self", path)]
        if kind == "component":
            return d["rows"][("component", path)]
        if kind == "callee":
            return d["contract"]
        if kind == "decl":
            return d["decl"]
        if kind == "names":
            return ""
        raise ValueError(kind)


def side(o, x):
    """What edit x did to base o: (write set, changed rows, per-definition row diffs)."""
    w = {d for d in set(o.defs) | set(x.defs)
         if o.value("self", d) != x.value("self", d)}
    w |= {t for t in set(o.types) | set(x.types) if o.types.get(t) != x.types.get(t)}
    memo = {}

    def changed(c):
        if c not in memo:
            memo[c] = o.value(*c) != x.value(*c)
        return memo[c]

    diffs = {}
    for d, r in x.defs.items():
        if d not in o.defs:
            diffs[d] = None  # new: proved from scratch
            continue
        r0 = o.defs[d]["rows"]
        diff = {c for c in set(r["rows"]) | set(r0) if r["rows"].get(c) != r0.get(c)}
        if diff:
            diffs[d] = diff
    return w, changed, diffs


def exemptible(diff, r0, r1):
    """The callee rows a re-proof would need exempt, or None when another
    row changed (own text, a revealed body, a changed declaration or type)."""
    if diff is None:
        return None
    callees = []
    for c in diff:
        kind = c[0]
        if kind == "callee" and c in r0 and c in r1:
            callees.append(c[1])
        elif kind in ("decl", "names", "type", "invariant") and (c in r0) != (c in r1):
            continue  # reached through a changed callee contract
        else:
            return None
    return callees


def judge(bmb, src_o, src_a, src_b, variants=VARIANTS):
    """The verdict of each variant on the pair (A, B) over base O:
    {"ww": definitions both wrote, "w": sizes of the write sets, "queries":
    {side: (reader rows asked, solver obligations)}, VARIANT: {"commute",
    "reprove", "conflicts" (the first 8), "n_conflicts", "readers" (the
    conflict readers the merge has), "readers_gone"}}."""
    vo, va, vb = bmb.reads(src_o), bmb.reads(src_a), bmb.reads(src_b)
    sides = {"a": side(vo, va), "b": side(vo, vb)}
    vers = {"a": va, "b": vb}
    srcs = {"a": src_a, "b": src_b}
    other = {"a": "b", "b": "a"}
    # Every reader-mode question the variants can ask, per side X (O -> X):
    # X's own re-proofs, and the other side's readers of X's changed callees.
    asks = {"a": set(), "b": set()}
    for x in "ab":
        _, changed_x, diffs_x = sides[x]
        for d, diff in diffs_x.items():
            r0, r1 = vo.defs[d]["rows"] if diff is not None else {}, vers[x].defs[d]["rows"]
            for f in exemptible(diff, r0, r1) or []:
                asks[x].add((f, vers[x].defs[d]["uses"]))
        y = other[x]
        for d in sides[y][2]:
            for c in vers[y].defs[d]["rows"]:
                if c[0] == "callee" and changed_x(c) and vo.value(*c) is not None \
                        and vers[x].value(*c) is not None:
                    asks[x].add((c[1], vers[y].defs[d]["uses"]))
    if not any(v in QUERYING for v in variants):
        asks = {"a": set(), "b": set()}  # nothing to exempt: ask nothing
    answers, queries = {}, {}
    for x in "ab":
        answers[x], qr = bmb.weaken_readers(src_o, srcs[x], asks[x])
        queries[x] = (len(asks[x]), qr)

    def exempt(variant, x, f, uses, y_writes=None):
        if variant not in QUERYING:
            return False
        verdict, revealed = answers[x][(f, uses)]
        if verdict not in EXEMPT:
            return False
        if y_writes is not None and revealed & y_writes:
            return False
        return True

    out = {"queries": queries}
    wa, wb = sides["a"][0], sides["b"][0]

    def in_merge(d):
        """Whether the definition-level merge has d: the side that wrote d
        decides (the write sets are disjoint when there is a merge)."""
        for x in "ab":
            if d in sides[x][0]:
                return d in vers[x].defs
        return d in vo.defs
    out["ww"] = sorted(wa & wb)
    out["w"] = (len(wa), len(wb))
    for variant in variants:
        reprove = {}
        for x in "ab":
            _, _, diffs_x = sides[x]
            rp = set()
            for d, diff in diffs_x.items():
                r0 = vo.defs[d]["rows"] if diff is not None else {}
                callees = exemptible(diff, r0, vers[x].defs[d]["rows"])
                uses = vers[x].defs[d]["uses"]
                if callees is None or not all(exempt(variant, x, f, uses) for f in callees):
                    rp.add(d)
            reprove[x] = rp
        conflicts = []
        for x in "ab":
            y = other[x]
            changed_x = sides[x][1]
            for d in sorted(reprove[y]):
                r = vers[y].defs[d]
                for c in sorted(r["rows"]):
                    if not changed_x(c):
                        continue
                    if c[0] == "callee" and vo.value(*c) is not None and vers[x].value(*c) is not None \
                            and exempt(variant, x, c[1], r["uses"], sides[y][0]):
                        continue
                    conflicts.append((x, d, c[0], c[1]))
        readers = {d for _, d, _, _ in conflicts}
        out[variant] = {"commute": not out["ww"] and not conflicts,
                        "reprove": {x: len(reprove[x]) for x in "ab"},
                        "conflicts": conflicts[:8], "n_conflicts": len(conflicts),
                        "readers": sorted(d for d in readers if in_merge(d)),
                        "readers_gone": len([d for d in readers if not in_merge(d)])}
    return out


def resolve(bmb, verdict, src_m, variant="world", cache=None):
    """ADR-0065 decision 4: the verdict of `variant` finished on the merge
    `src_m` (None when there is none). None when the pair commutes (nothing
    to do); otherwise {"resolved": the merge checks and every conflict reader
    it has proves, "defs": readers proved, "obligations", "merge": whether
    there was a merge to prove on}. A pair whose write sets overlap has no
    merge and stays a conflict. With `cache` the readers are proved through
    that incremental cache (a build gate on the merge then reuses their
    proofs)."""
    v = verdict[variant]
    if v["commute"]:
        return None
    if verdict["ww"] or src_m is None:
        return {"resolved": False, "defs": 0, "obligations": 0, "merge": False}
    kind = f"reprove_{variant}"
    if v["readers"]:
        ok, n, obl = bmb.verify(src_m, v["readers"], kind, cache)
    else:
        ok, n, obl = bmb.checks(src_m, kind), 0, 0
    return {"resolved": ok, "defs": n, "obligations": obl, "merge": True}


def decide(bmb, src_o, src_a, src_b, merge, variant="world", cache=None):
    """`judge` of `variant` finished by `resolve`. `merge` is called, only
    when a re-proof is needed, to write the definition-level merge; it returns
    its source directory, or None when the merge cannot be built.
    {"mergeable", "how": "independent" | "reproved" | None, "reason":
    "write-overlap" | "reproof-failed" | None, "verdict", "resolve"}."""
    verdict = judge(bmb, src_o, src_a, src_b, variants=(variant,))
    if verdict[variant]["commute"]:
        return {"mergeable": True, "how": "independent", "reason": None, "verdict": verdict, "resolve": None}
    if verdict["ww"]:
        return {"mergeable": False, "how": None, "reason": "write-overlap", "verdict": verdict,
                "resolve": resolve(bmb, verdict, None, variant, cache)}
    r = resolve(bmb, verdict, merge(), variant, cache)
    ok = r["resolved"]
    return {"mergeable": ok, "how": "reproved" if ok else None, "reason": None if ok else "reproof-failed",
            "verdict": verdict, "resolve": r}
