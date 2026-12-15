#!/usr/bin/env python3
"""Predicates of the same meaning under different names, across programs
(README.md, "The same predicate twice"). No model.

    vocab.py pairs LANG_BMB BMB_PACKAGES
        the counts of predicates and of pairs, without asking the gate
    vocab.py ask LANG_BMB BMB_PACKAGES ACROSS.json OUT.json
        ask the gate about each pair, write the rows, print the report
    vocab.py report OUT.json

The seven programs of `across.py`. Two predicates (`spec fn`) of different
programs are

  * K1, of the same form, when the compiler gives them the same `id` (read
    from ACROSS.json, the rows of `across.py`; not counted again);
  * K3, proved the same, when their parameter types and result type are the
    same text and the gate proves a lemma with an empty body,
    `ensures f(args) == g(args)`, whose `#[uses]` lists both and every
    predicate they reach. A confirmed counterexample makes the pair
    `different`; anything else (a counterexample with something unknown, no
    answer, a lemma the checker rejects) is `undecided`.

The lemma is put in the program of the port with the five packages, in the
unit of the predicate that is not the standard library's; a standard-library
predicate is called as `std::unit::name`. A pair of two standard-library
predicates is inside one program and is counted, not asked. The parameters
are passed in the order written: a pair that is the same only with two
parameters of one type swapped is not found.

A predicate is recursive when it has a `decreases` clause; pairs with one
are reported apart.

The second table (`saturation`) takes the packages in the order they entered
the repository and gives, per package, its predicates, how many predicates of
what came before it names, and how many of its own are K1 or K3 with one
that came before.
"""
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import count  # noqa: E402
import fits  # noqa: E402

ORDER = ["hex", "hmac", "siphash", "percent_encoding", "semver"]


def lemma(n, f, g, uses):
    """The lemma that `f` and `g` agree on every argument. `f` and `g` are
    {call, params}; the parameters are `f`'s."""
    ps = ", ".join(f"{pn}: {pt}" for pn, pt in f["params"])
    args = ", ".join(pn for pn, _ in f["params"])
    return (f"    #[uses({', '.join(uses)})]\n    proof fn fits_probe_{n}({ps})\n"
            f"        ensures {f['call']}({args}) == {g['call']}({args}),\n    {{\n    }}\n")


def judge(answer):
    if answer["status"] == "verified":
        return "same"
    if answer["status"] == "failed" and answer.get("confirmed"):
        return "different"
    return "undecided"


def closure(edges, roots):
    seen, todo = set(), list(roots)
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += edges.get(x, ())
    return seen


def predicates(root, packages):
    """Per program, its own predicates {path, call, params, result, sig,
    recursive, reach}; the port-and-packages program; and, per package, the
    counts of the saturation table that need no gate."""
    exe = os.environ.get("BMB", str(root / "target/release/bmb"))
    cache = Path(os.environ.get("BMB_CACHE", str(root / "target/port-proof")))
    progs = dict(fits.programs(root, packages, cache))
    big = progs.pop("port and packages")()
    out = collections.defaultdict(list)
    uses = {}  # package -> {(from, to)}: predicates of another program it names

    def take(prog, std):
        edges = collections.defaultdict(set)
        l2 = subprocess.run([exe, "map", "L2", *prog.files], capture_output=True, text=True).stdout.splitlines()[1:]
        l2 = [json.loads(x) for x in l2]
        spec = {x["path"] for x in prog.rows if x["def_kind"] == "spec fn"}
        for x in l2:
            if x.get("kind") == "spec_calls":
                edges[x["from"]].add(x["to"])
        owner = {}
        for x in prog.rows:
            f = prog.file_of(x)
            if f is None:
                continue
            owner[x["path"]] = "std" if std else ("port" if "/selfhost/" in f else Path(f).parent.parent.name)
        for x in prog.rows:
            if x["def_kind"] != "spec fn" or x["path"] not in owner:
                continue
            name, generics, params, _, rtype = count.parse_signature(x["signature"].split("spec ", 1)[1])
            path = x["path"]
            full = lambda p: p if p.startswith("std::") or not std else f"std::{p}"
            out[owner[path]].append({
                "path": full(path), "call": full(path), "params": params, "result": rtype, "generics": generics,
                "sig": (generics, tuple(t for _, t in params), rtype), "recursive": x["decreases"] is not None,
                "reach": sorted(full(p) for p in closure(edges, [path]) if p in spec)})
        if not std:
            for x in l2:
                if x.get("kind") in ("spec_calls", "contract", "uses") and x["to"] in spec:
                    a, b = owner.get(x["from"]), owner.get(x["to"], "std")
                    if a in ORDER and b != a:
                        uses.setdefault(a, set()).add((x["from"], x["to"], b))
        return owner

    owner = take(big, False)
    fns = collections.Counter(owner[x["path"]] for x in big.rows if x["def_kind"] == "fn" and x["path"] in owner)
    for name, make in progs.items():
        take(make(), True)
    return dict(out), big, uses, fns


def pairs_of(preds):
    """The pairs of predicates of different programs with the same
    signature text, and the number of such pairs inside one program."""
    flat = [(n, p) for n in sorted(preds) for p in preds[n]]
    across, within = [], 0
    for i, (a, f) in enumerate(flat):
        for b, g in flat[i + 1:]:
            if f["sig"] != g["sig"]:
                continue
            if a == b:
                within += 1
            else:
                across.append(((a, f), (b, g)))
    return across, within


def ask(root, packages, across_json, out):
    preds, big, uses, fns = predicates(root, packages)
    pairs, within = pairs_of(preds)
    probes, rows = [], []
    for (a, f), (b, g) in pairs:
        if a == "std":  # the lemma sits with the predicate that is not the library's
            (a, f), (b, g) = (b, g), (a, f)
        unit = f["path"].split("::")[0]
        n = len(probes)
        probes.append({"unit": unit, "extra": "", "text": lemma(n, f, g, sorted(set(f["reach"]) | set(g["reach"])))})
        rows.append({"a": f["path"], "in_a": a, "b": g["path"], "in_b": b, "recursive": f["recursive"] or g["recursive"]})
    t0 = os.times()
    answers = fits.run_probes(big, probes)
    t1 = os.times()
    for r, ans in zip(rows, answers):
        r["verdict"] = judge(ans)
        r["status"] = ans["status"]
    ids = collections.defaultdict(set)
    k1 = json.loads(Path(across_json).read_text(encoding="utf-8"))
    for n, ds in k1["programs"].items():
        for d in ds:
            if d["kind"] == "spec fn":
                ids[d["id"]].add((n, d["path"] if n != "std" else f"std::{d['path']}"))
    k1_mates = collections.defaultdict(set)  # (program, path) -> programs
    for group in ids.values():
        for n, p in group:
            k1_mates[(n, p)] |= {m for m, _ in group if m != n}
    git = lambda d: subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    result = {
        "lang_bmb": git(root), "bmb_packages": git(packages),
        "cpu_s": round((t1.children_user + t1.children_system) - (t0.children_user + t0.children_system), 1),
        "predicates": {n: [{"path": p["path"], "recursive": p["recursive"], "k1": sorted(k1_mates[(n, p["path"])])} for p in ps]
                       for n, ps in preds.items()},
        "pairs": rows, "pairs_within_a_program": within,
        "names_before": {a: sorted(map(list, es)) for a, es in uses.items()}, "fns": dict(fns),
    }
    Path(out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(report(result))
    return 0


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "0/0"


def tables(result):
    preds = result["predicates"]
    k3 = collections.defaultdict(set)
    asked = collections.defaultdict(set)
    for r in result["pairs"]:
        for me, mine, other in ((r["a"], r["in_a"], r["in_b"]), (r["b"], r["in_b"], r["in_a"])):
            asked[(mine, me)].add(r["verdict"])
            if r["verdict"] == "same":
                k3[(mine, me)].add(other)
    per = {}
    for n, ps in preds.items():
        k1 = [p for p in ps if p["k1"]]
        both = [p for p in ps if p["k1"] or k3[(n, p["path"])]]
        per[n] = {"predicates": len(ps), "recursive": sum(p["recursive"] for p in ps), "k1": len(k1),
                  "k3": sum(1 for p in ps if k3[(n, p["path"])]), "mate": len(both),
                  "undecided_only": sum(1 for p in ps if asked[(n, p["path"])] == {"undecided"} and not p["k1"])}
    return per, k3


def report(result) -> str:
    per, k3 = tables(result)
    names = sorted(per)
    L = [f"lang-bmb {result['lang_bmb'][:8]}, bmb-packages {result['bmb_packages'][:7]}. Probe CPU {result['cpu_s']} s.", "",
         "| Program | Predicates | of which recursive | Same form elsewhere (K1) | Proved the same elsewhere (K3) | Either | Asked, undecided only |",
         "| --- | --- | --- | --- | --- | --- | --- |"]
    for n in names:
        p = per[n]
        L.append(f"| `{n}` | {p['predicates']} | {p['recursive']} | {p['k1']} | {p['k3']} | {pct(p['mate'], p['predicates'])} | {p['undecided_only']} |")
    rows = result["pairs"]
    L += ["", f"Pairs of the same signature text across programs: {len(rows)} (inside one program, not asked: {result['pairs_within_a_program']}).", "",
          "| Pairs | same | different | undecided | of the undecided, rejected by the checker |", "| --- | --- | --- | --- | --- |"]
    for label, rs in (("without a recursive predicate", [r for r in rows if not r["recursive"]]),
                      ("with a recursive predicate", [r for r in rows if r["recursive"]]), ("all", rows)):
        c = collections.Counter(r["verdict"] for r in rs)
        L.append(f"| {label} ({len(rs)}) | {c['same']} | {c['different']} | {c['undecided']} | {sum(r['status'] in ('rejected', 'not probed') for r in rs)} |")
    others = [n for n in names if n != "port"]
    total = sum(per[n]["predicates"] for n in others)
    mate = sum(per[n]["mate"] for n in others)
    c = collections.Counter(r["verdict"] for r in rows)
    decided = c["same"] + c["different"]
    if rows and 10 * decided < 7 * len(rows):
        word = "not measured (fewer than 70% of the pairs are decided)"
    else:
        word = "the vocabulary is split" if 10 * mate >= total else "the vocabulary is not the bottleneck on this material"
    L += ["", f"The six programs other than the port: {pct(mate, total)} of their predicates have one of the same meaning in another program "
          f"(line 10%); decided pairs {pct(decided, len(rows))} (line 70%). **{word.capitalize()}.**", "",
          "Saturation, the packages in the order they entered:", "",
          "| Package | Predicates | Executable definitions | New predicates per executable definition | Predicates of what came before that it names | Uses of them | Own predicates the same (K1 or K3) as one before |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    preds = result["predicates"]
    for i, n in enumerate(ORDER):
        if n not in per:
            continue
        before = {"std", *ORDER[:i]}
        es = [e for e in result["names_before"].get(n, []) if e[2] in before]
        same = sum(1 for p in preds.get(n, []) if (set(p["k1"]) | k3[(n, p["path"])]) & before)
        fn = result["fns"].get(n, 0)
        L.append(f"| `{n}` | {per[n]['predicates']} | {fn} | {per[n]['predicates'] / max(fn, 1):.2f} | {len({e[1] for e in es})} | {len(es)} | {same} |")
    same = sorted((r["a"], r["b"]) for r in rows if r["verdict"] == "same")
    if same:
        L += ["", "Proved the same:", ""] + [f"- `{a}` and `{b}`" for a, b in same]
    return "\n".join(L)


def main(argv):
    if len(argv) == 3 and argv[1] == "report":
        print(report(json.loads(Path(argv[2]).read_text(encoding="utf-8"))))
        return 0
    if len(argv) == 4 and argv[1] == "pairs":
        preds, _, _, _ = predicates(Path(argv[2]).resolve(), Path(argv[3]).resolve())
        pairs, within = pairs_of(preds)
        print(json.dumps({"predicates": {n: len(ps) for n, ps in sorted(preds.items())},
                          "recursive": sum(p["recursive"] for ps in preds.values() for p in ps),
                          "pairs_across": len(pairs), "pairs_within": within}))
        return 0
    if len(argv) == 6 and argv[1] == "ask":
        return ask(Path(argv[2]).resolve(), Path(argv[3]).resolve(), argv[4], argv[5])
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
