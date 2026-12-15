#!/usr/bin/env python3
"""What a contract tree costs, and how often a law is called (README.md,
"Above the leaves"). No model.

    tree.py measure LANG_BMB BMB_PACKAGES OUT.json
    tree.py report OUT.json

The programs are the unit files of the standard library (LANG_BMB/lib/std,
each proved on its own) and the five packages of BMB_PACKAGES. Each is proved
once, without a cache.

  * A *node* is an executable definition of the program's own files that has
    proof obligations. Its *depth* is 0 when it calls no other executable
    definition of its program (a *leaf*; calls into the standard library or
    another package do not count), else one more than the deepest definition
    it calls. Definitions that call each other in a cycle are one node of the
    graph.
  * Per node: the solver resource of its proof (`rlimit` of its row of
    `bmb verify`), and three counts of lines of its text as written (`lines`):
    body, contract, proof text.
  * The check: a leaf's body is mutated (`bmb mutate`), and when the leaf is
    still proved, the program is proved again over a warm cache; a proved
    node above the leaves that is encoded again would mean its proof read
    the leaf's body (one that is not proved is encoded on every run). The first ten such mutants of each program are taken.
  * Laws: per `proof fn`, the definitions that call it (`proof_calls` edges);
    per executable definition, the definitions that call it (`calls`). A
    caller in another program is counted apart.

The port is not measured; its `proof fn`s and their callers are one line.
"""
import collections
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import across  # noqa: E402

CONTRACT = ("requires", "ensures", "decreases")
PROOF = ("invariant ", "assert(", "assert ", "decreases ")
CHECK = 10


def lines(src, line, laws):
    """(body, contract, proof text) lines of the definition declared at
    `line` (1-based) of the file lines `src`.

    Contract: the lines between the declaring line and the body's `{`.
    Proof text: a `#[uses(..)]` line above the declaration; inside the body,
    a line that starts with `invariant`, `assert` or `decreases`, every line
    of a `proof { .. }` block, and a statement that is a call of one of
    `laws` (the names of the `proof fn`s the definition calls). Body: the
    other lines between the body's braces. Blank lines and `//` lines are
    counted nowhere; the declaring line and the two braces of the body are
    counted nowhere."""
    text = across.body_of(src, line)
    if text is None:
        return 0, 0, 0
    k = line - 1
    contract = 0
    first = src[k]
    indent = len(first) - len(first.lstrip())
    if not first.rstrip().endswith("{"):
        k += 1
        while not src[k].startswith(" " * indent + "{"):
            contract += bool(src[k].strip()) and not src[k].strip().startswith("//")
            k += 1
    proof = sum(1 for j in range(line - 2, -1, -1) if src[j].strip().startswith("#[uses(")
                and all(src[i].strip().startswith("#[") for i in range(j, line - 1)))
    body, depth = 0, None
    law = re.compile(r"(?:[A-Za-z_][A-Za-z_0-9]*::)*(" + "|".join(map(re.escape, sorted(laws))) + r")\s*\(.*;$") if laws else None
    for raw in text.split("\n"):
        s = raw.strip()
        if not s or s.startswith("//"):
            continue
        if depth is not None:
            proof += 1
            depth += s.count("{") - s.count("}")
            if depth <= 0:
                depth = None
        elif s.startswith("proof {"):
            proof += 1
            depth = s.count("{") - s.count("}")
            if depth <= 0:
                depth = None
        elif s.startswith(PROOF) or (law and law.match(s)):
            proof += 1
        else:
            body += 1
    return body, contract, proof


def depths(nodes, calls):
    """Depth per definition: 0 for one that calls no other definition of
    `nodes`; cycles are one node."""
    index, low, on, stack, comp = {}, {}, set(), [], {}
    counter = [0]

    def visit(v):  # Tarjan, iterative
        work = [(v, iter(sorted(calls.get(v, ()))))]
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        while work:
            x, it = work[-1]
            for w in it:
                if w not in nodes:
                    continue
                if w not in index:
                    index[w] = low[w] = counter[0]
                    counter[0] += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(sorted(calls.get(w, ())))))
                    break
                if w in on:
                    low[x] = min(low[x], index[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[x])
                if low[x] == index[x]:
                    while True:
                        w = stack.pop()
                        on.discard(w)
                        comp[w] = x
                        if w == x:
                            break

    for v in sorted(nodes):
        if v not in index:
            visit(v)
    out = {}

    def depth(c):
        if c not in out:
            out[c] = -1  # never read: the graph of components has no cycle
            below = {comp[w] for v in nodes if comp[v] == c for w in calls.get(v, ()) if w in nodes and comp[w] != c}
            out[c] = 1 + max(map(depth, below)) if below else 0
        return out[c]

    return {v: depth(comp[v]) for v in nodes}


def run(exe, *args):
    return subprocess.run([exe, *args], capture_output=True, text=True)


def program(exe, name, files, own, std):
    """Prove the program and read its nodes and call edges."""
    files = [str(Path(f).resolve()) for f in files]
    own = {str(Path(f).resolve()) for f in own}
    full = (lambda p: p if p.startswith("std::") else f"std::{p}") if std else (lambda p: p)
    t0 = os.times()
    proved = {x["def"]: x for x in map(json.loads, (l for l in run(exe, "verify", *files).stdout.splitlines() if l.startswith('{"def"')))}
    t1 = os.times()
    rows = [x for x in map(json.loads, run(exe, "map", "L1", *files).stdout.splitlines()[1:]) if "def_kind" in x]
    mine = {x["path"]: x for x in rows if not x.get("library") and str(Path(x["file"]).resolve()) in own}
    edges = collections.defaultdict(lambda: collections.defaultdict(set))
    for x in map(json.loads, run(exe, "map", "L2", *files).stdout.splitlines()[1:]):
        if x.get("kind") in ("calls", "proof_calls"):
            edges[x["kind"]][x["from"]].add(x["to"])
    fns = {p for p, x in mine.items() if x["def_kind"] == "fn"}
    depth = depths(fns, edges["calls"])
    src = {}
    nodes = []
    for p in sorted(fns):
        x, v = mine[p], proved.get(p)
        if not v or not v["obligations"]:
            continue
        f = str(Path(x["file"]).resolve())
        src.setdefault(f, Path(f).read_text(encoding="utf-8").split("\n"))
        laws = {q.split("::")[-1] for q in edges["proof_calls"].get(p, ())}
        body, contract, proof = lines(src[f], x["line"], laws)
        nodes.append({"program": name, "path": full(p), "depth": depth[p], "status": v["status"], "obligations": v["obligations"],
                      "rlimit": v["rlimit"], "body": body, "contract": contract, "proof": proof})
    callers = []  # (kind, callee, caller, the callee is the program's own)
    for kind in ("calls", "proof_calls"):
        for a, bs in edges[kind].items():
            if a in mine:
                callers += [(kind, full(b) if b in mine else b, full(a), b in mine) for b in bs]
    defs = [{"path": full(p), "kind": x["def_kind"]} for p, x in sorted(mine.items()) if x["def_kind"] in ("fn", "proof fn")]
    cpu = (t1.children_user + t1.children_system) - (t0.children_user + t0.children_system)
    leaves = [p for p in sorted(fns) if depth[p] == 0 and proved.get(p, {}).get("obligations")]
    above = {p for p in fns if depth[p] > 0 and proved.get(p, {}).get("status") == "verified"}
    return nodes, callers, defs, cpu, check(exe, files, mine, leaves, above)


def check(exe, files, mine, leaves, above):
    """The first CHECK mutants of leaves that leave the leaf proved: the
    nodes above the leaves that a warm run encodes again."""
    work = Path(tempfile.mkdtemp(prefix="tree-"))
    out = []
    try:
        copies = []
        for i, f in enumerate(files):
            d = work / str(i)
            d.mkdir()
            shutil.copy(f, d / Path(f).name)
            copies.append(str(d / Path(f).name))
        cache = work / "cache"
        run(exe, "verify", "--cache", str(cache), *copies)
        for leaf in leaves:
            if len(out) >= CHECK:
                break
            target = copies[files.index(str(Path(mine[leaf]["file"]).resolve()))]
            original = Path(target).read_text(encoding="utf-8")
            # A leaf `bmb mutate` does not take (a method) prints a sentence, not rows.
            for m in map(json.loads, (l for l in run(exe, "mutate", "--def", leaf, *copies).stdout.splitlines() if l.startswith("{"))):
                if "text" not in m or len(out) >= CHECK:
                    continue
                warm = work / "warm"
                shutil.rmtree(warm, ignore_errors=True)
                shutil.copytree(cache, warm)
                Path(target).write_text(m["text"], encoding="utf-8")
                r = run(exe, "verify", "--cache", str(warm), "--stats", str(work / "stats.json"), *copies)
                Path(target).write_text(original, encoding="utf-8")
                status = {x["def"]: x["status"] for x in map(json.loads, (l for l in r.stdout.splitlines() if l.startswith('{"def"')))}
                if status.get(leaf) != "verified":
                    continue
                encoded = json.loads((work / "stats.json").read_text())["encoded"]
                out.append({"leaf": leaf, "site": m["site"], "encoded": encoded, "above_encoded": sorted(set(encoded) & above)})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def measure(root, packages, out):
    exe = os.environ.get("BMB", str(root / "target/release/bmb"))
    nodes, callers, defs, checks, cpu = [], [], [], {}, 0.0

    def add(name, files, own, std=False):
        nonlocal cpu
        n, c, d, t, k = program(exe, name, files, own, std)
        nodes.extend(n)
        callers.extend((name, *x) for x in c)
        defs.extend(dict(x, program=name) for x in d)
        checks.setdefault(name, []).extend(k)
        cpu += t

    for f in sorted((root / "lib/std").glob("*.bmb")):
        add("std", [f], [f], True)
    for p in sorted((packages / "packages").iterdir()):
        own = sorted((p / "src").glob("*.bmb"))
        also = sorted((packages / "packages/hex/src").glob("*.bmb")) if p.name == "percent_encoding" else []
        add(p.name, own + also, own)
    port = sorted((root / "selfhost").glob("*.bmb"))
    law_rows = [json.loads(x) for x in run(exe, "map", "L2", *map(str, port)).stdout.splitlines()[1:]]
    port_l1 = [x for x in map(json.loads, run(exe, "map", "L1", *map(str, port)).stdout.splitlines()[1:]) if x.get("def_kind") == "proof fn" and not x.get("library")]
    port_calls = collections.Counter(x["to"] for x in law_rows if x.get("kind") == "proof_calls")
    git = lambda d: subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    result = {"lang_bmb": git(root), "bmb_packages": git(packages), "cpu_s": round(cpu, 1), "nodes": nodes, "defs": defs,
              "callers": sorted(map(list, set(callers))), "checks": checks,
              "port_laws": {x["path"]: port_calls[x["path"]] for x in port_l1}}
    Path(out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(report(result))
    return 0


def called(result):
    """Per own definition of the measured programs: [callers in its
    program, callers in another program]."""
    out = {d["path"]: [set(), set()] for d in result["defs"]}
    home = {d["path"]: d["program"] for d in result["defs"]}
    for prog, kind, callee, caller, _ in result["callers"]:
        if callee in out and caller != callee:
            out[callee][home[callee] != prog].add(caller)
    return out


def med(xs):
    return statistics.median(xs) if xs else 0


def report(result) -> str:
    nodes = result["nodes"]
    L = [f"lang-bmb {result['lang_bmb'][:8]}, bmb-packages {result['bmb_packages'][:7]}. Proof CPU {result['cpu_s']} s.", "",
         "| Depth | Nodes | Resource / body line (median, max) | Contract lines / body line (median, max) | Proof-text lines / body line (median, max) | (Contract + proof text) / body (median) | Resource (sum) |",
         "| --- | --- | --- | --- | --- | --- | --- |"]
    ratio = lambda n, k: n[k] / max(n["body"], 1)
    both = lambda n: (n["contract"] + n["proof"]) / max(n["body"], 1)
    groups = [(str(d), [n for n in nodes if n["depth"] == d]) for d in sorted({n["depth"] for n in nodes})]
    upper = [n for n in nodes if n["depth"] >= 1]
    for label, ns in groups + [("1 and above", upper), ("all", nodes)]:
        if not ns:
            continue
        cell = lambda k: f"{med([ratio(n, k) for n in ns]):.2f}, {max(ratio(n, k) for n in ns):.2f}"
        L.append(f"| {label} | {len(ns)} | {med([ratio(n, 'rlimit') for n in ns]):.0f}, {max(ratio(n, 'rlimit') for n in ns):.0f} | "
                 f"{cell('contract')} | {cell('proof')} | {med([both(n) for n in ns]):.2f} | {sum(n['rlimit'] for n in ns)} |")
    if len(upper) < 30:
        word = "not measured (fewer than 30 nodes above the leaves)"
    else:
        word = "the tree stands at the depth of this material" if med([both(n) for n in upper]) <= 2 else "the tree stands only where it is shallow"
    L += ["", f"Nodes above the leaves: {len(upper)}; the median of (contract + proof text) / body among them: "
          f"{med([both(n) for n in upper]):.2f} (line 2). **{word.capitalize()}.**", ""]
    checks = [c for cs in result["checks"].values() for c in cs]
    hit = [c for c in checks if c["above_encoded"]]
    L += [f"The check: {len(checks)} mutants of leaves that left the leaf proved (" + ", ".join(f"`{n}` {len(cs)}" for n, cs in sorted(result["checks"].items()))
          + f"); a node above the leaves was encoded again in {len(hit)}."
          + (" **A defect to report: " + "; ".join(f"`{c['leaf']}` site {c['site']}: {', '.join(c['above_encoded'])}" for c in hit) + ".**" if hit else ""), ""]
    by = called(result)
    kind = {d["path"]: d["kind"] for d in result["defs"]}
    L += ["| Kind | Definitions | Never called | Callers (median, max) | Called from another program |", "| --- | --- | --- | --- | --- |"]
    stats = {}
    for k in ("proof fn", "fn"):
        counts = [len(a) + len(b) for p, (a, b) in by.items() if kind[p] == k]
        stats[k] = counts
        L.append(f"| `{k}` | {len(counts)} | {sum(c == 0 for c in counts)} | {med(counts):g}, {max(counts, default=0)} | "
                 f"{sum(1 for p, (a, b) in by.items() if kind[p] == k and b)} |")
    if len(stats["proof fn"]) < 30:
        word = "not measured (fewer than 30 laws)"
    else:
        word = "laws are called more" if med(stats["proof fn"]) > med(stats["fn"]) else "not on this material"
    L += ["", f"Laws against executable definitions, by the median number of callers: **{word}.**", "",
          f"The port (not measured above): {len(result['port_laws'])} `proof fn`, {sum(v == 0 for v in result['port_laws'].values())} never called, "
          f"at most {max(result['port_laws'].values(), default=0)} callers."]
    return "\n".join(L)


def main(argv):
    if len(argv) == 5 and argv[1] == "measure":
        return measure(Path(argv[2]).resolve(), Path(argv[3]).resolve(), argv[4])
    if len(argv) == 3 and argv[1] == "report":
        print(report(json.loads(Path(argv[2]).read_text(encoding="utf-8"))))
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
