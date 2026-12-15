#!/usr/bin/env python3
"""Finding a definition by a contract (README.md, "Found by its contract").

A requirement is a declaration without a body: signature, effects,
`requires`, `ensures`. A definition of the repository *fits* it when a
definition with the requirement's declaration whose body is the call of that
definition passes the proof gate (`bmb verify --def`). The compiler is not
changed; this script writes the probes and reads the gate's rows.

    fits.py materials LANG_BMB BMB_PACKAGES
        the definitions a measure would ask about, per program
    fits.py questions LANG_BMB BMB_PACKAGES [--def PATH]... [--limit N]
        the questions of the four conditions, as JSONL, without asking them
    fits.py ask LANG_BMB BMB_PACKAGES OUT.jsonl [--def PATH]... [--limit N] [--sample]
        ask them: a row per question, then a summary on stdout. With
        `--sample`, condition (a) asks about one mutant per definition: of
        the mutants the gate rejects, the one with the lowest site number

The repository is asked as programs (`programs`): the port with the five
packages (the standard-library units they name come along as `std::..`), and
each standard-library unit file on its own. A question about a definition is
asked in the program that holds it.

Three stages.

  * Front: the executable definitions with the same multiset of parameter
    types, the same result type and generics, and effects within the
    requirement's. Nothing a type check would accept is dropped. Each way of
    matching the parameters by type is tried, up to `PERMS` per candidate.
  * Judge: the probe, twice. First as written; then with `#[uses(..)]` of the
    spec fns the two contracts name, which lets the gate unfold them.
  * Verdict: `fits` (a probe is proved; `by` says which), `misses` (the last
    probe that checked has a refuted clause with a counterexample),
    `undecided`, `unproved` (the candidate itself is not proved: never a
    fit), `rejected` (no probe passes the checker).

Reads BMB (default LANG_BMB/target/release/bmb) and BMB_CACHE (a proof cache
of the port, default LANG_BMB/target/port-proof; copied, not written).
"""
import collections
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import across  # noqa: E402
import count  # noqa: E402

PERMS = 6
INTS = {"u8", "u16", "u32", "u64", "usize", "i8", "i16", "i32", "i64", "isize"}


class Program:
    """A set of files asked as one program: its L1 rows and contract edges."""

    def __init__(self, exe, files, cache=None):
        self.exe, self.files, self.cache = exe, [str(Path(f).resolve()) for f in files], cache
        pre = ["--cache", str(cache)] if cache else []
        run = lambda *a: subprocess.run([exe, *a], capture_output=True, text=True).stdout.splitlines()[1:]
        self.rows = [x for x in map(json.loads, run("map", *pre, "L1", *self.files)) if "def_kind" in x]
        if not self.rows:
            sys.exit(f"fits: the program of {self.files[0]} gives no rows")
        self.units = {x["path"] for x in map(json.loads, run("map", "L0", *self.files)) if x.get("kind") == "unit"}
        self.types = {x["path"] for x in self.rows if x["def_kind"] in ("struct", "enum", "trait")}
        self.by_path = {x["path"]: x for x in self.rows}
        self.spec = {x["path"] for x in self.rows if x["def_kind"] == "spec fn"}
        self.names = collections.defaultdict(set)  # definition -> the spec fns its contract names
        for x in map(json.loads, run("map", "L2", *self.files)):
            if x.get("kind") == "contract" and x["to"] in self.spec:
                self.names[x["from"]].add(x["to"])
        self.src = {f: Path(f).read_text(encoding="utf-8") for f in self.files}
        self.fns = [self.shape(x) for x in self.rows if x["def_kind"] == "fn"]

    def file_of(self, row):
        """The program's file that holds the row's definition; None for a
        library unit."""
        if row.get("library"):
            return None
        f = str(Path(row["file"]).resolve())
        return f if f in self.src else None

    def shape(self, row):
        unit = count.unit_of(row["path"], self.units)
        name, generics, params, rname, rtype = count.parse_signature(row["signature"])
        tparams = set(re.findall(r"[<,]\s*([A-Za-z_][A-Za-z_0-9]*)", generics))
        ct = lambda t: count.canon_type(t, unit, self.types, tparams)
        return {"path": row["path"], "unit": unit, "name": name, "generics": generics,
                "params": params, "ptypes": [ct(t) for _, t in params], "rname": rname, "rtype": rtype,
                "crtype": ct(rtype), "effects": effects(row["effects"]), "row": row}


def effects(text):
    return frozenset(e.strip() for e in text.split(",") if e.strip() != "pure")


def requirement(prog, row):
    """The requirement that is a definition's own declaration."""
    s = prog.shape(row)
    return {"unit": s["unit"], "generics": s["generics"], "params": list(s["params"]), "rname": s["rname"],
            "rtype": s["rtype"], "effects": row["effects"], "requires": list(row["requires"]),
            "ensures": list(row["ensures"]), "extra": ""}


def front(prog, req):
    """The candidates of a requirement: (shape, [parameter matchings]). A
    matching lists, per candidate parameter, the requirement's parameter
    passed there."""
    unit = req["unit"]
    tparams = set(re.findall(r"[<,]\s*([A-Za-z_][A-Za-z_0-9]*)", req["generics"]))
    ct = lambda t: count.canon_type(t, unit, prog.types, tparams)
    ptypes = [ct(t) for _, t in req["params"]]
    rtype = ct(req["rtype"])
    want = effects(req["effects"])
    out = []
    for c in prog.fns:
        if c["generics"] != req["generics"] or c["crtype"] != rtype or sorted(c["ptypes"]) != sorted(ptypes):
            continue
        if not c["effects"] <= want:
            continue
        # Per candidate position, the requirement's positions of that type.
        pools = [[k for k, t in enumerate(ptypes) if t == ct_c] for ct_c in c["ptypes"]]
        ways = [w for w in itertools.product(*pools) if len(set(w)) == len(w)]
        ways.sort(key=lambda w: (w != tuple(range(len(w))), w))  # as written first
        out.append((c, ways[:PERMS], len(ways)))
    return out


def named_specs(prog, req, cand):
    """The spec fns the requirement's clauses and the candidate's contract
    name, by full path."""
    found = set(prog.names.get(cand["path"], ()))
    for clause in req["requires"] + req["ensures"]:
        for m in re.finditer(r"([A-Za-z_][A-Za-z_0-9]*(?:::[A-Za-z_][A-Za-z_0-9]*)*)\s*\(", clause):
            w = m.group(1)
            for p in (w, f"{req['unit']}::{w}"):
                if p in prog.spec or p in req.get("new_specs", ()):
                    found.add(p)
    return sorted(found)


def probe_text(n, req, cand, way, uses):
    ren = lambda t: re.sub(r"\bself\b", "self0", t)
    ps = ", ".join(f"{ren(pn)}: {pt}" for pn, pt in req["params"])
    rname, rtype = req["rname"], req["rtype"]
    ret = "" if rtype == "()" and rname is None else (f" -> ({rname}: {rtype})" if rname else f" -> {rtype}")
    lines = [f"    #[effects({req['effects']})]"]
    if uses:
        lines.append(f"    #[uses({', '.join(uses)})]")
    lines.append(f"    fn fits_probe_{n}{req['generics']}({ps}){ret}")
    lines += [f"        requires {ren(e)}," for e in req["requires"]]
    lines += [f"        ensures {ren(e)}," for e in req["ensures"]]
    args = ", ".join(ren(req["params"][k][0]) for k in way)
    lines.append(f"    {{ {cand['path']}({args}) }}")
    return "\n".join(lines) + "\n"


def run_probes(prog, probes, replace=None):
    """The gate's answer to each probe {unit, text, extra}: status
    (`verified`, `failed`, `rejected`, `not probed`), whether a refuted
    clause came with a counterexample, and whether one of them is `confirmed`
    (a model of everything the clause names, none of it left unknown). `replace` maps a file to another text
    for this run (a mutant)."""
    src = dict(prog.src)
    src.update(replace or {})
    answers = [None] * len(probes)
    live = []
    for n, p in enumerate(probes):
        f = next((f for f in prog.files if Path(f).stem == p["unit"] and src[f].rstrip().endswith("}")), None)
        if f is None:
            answers[n] = {"status": "not probed", "counterexample": False}
        else:
            live.append((n, f))
    work = Path(tempfile.mkdtemp(prefix="fits-"))
    cache = None
    if prog.cache:
        cache = work / "cache"
        shutil.copytree(prog.cache, cache)
    try:
        while live:
            tmp = work / "src"
            shutil.rmtree(tmp, ignore_errors=True)
            names, where = {}, {}
            for i, f in enumerate(prog.files):
                d = tmp / str(i)
                d.mkdir(parents=True)
                text = src[f].rstrip()
                body = text[: text.rindex("}")]
                line = body.count("\n") + 1
                extras = set()
                for n, pf in live:
                    if pf != f:
                        continue
                    t = probes[n]["text"]
                    if probes[n].get("extra") and probes[n]["extra"] not in extras:
                        extras.add(probes[n]["extra"])
                        t = probes[n]["extra"] + t
                    for k in range(t.count("\n")):
                        where[(str(d / Path(f).name), line + k)] = n
                    body += t
                    line += t.count("\n")
                (d / Path(f).name).write_text(body + "}\n", encoding="utf-8")
                names[f] = str(d / Path(f).name)
            args = [a for n, _ in live for a in ("--def", f"{probes[n]['unit']}::fits_probe_{n}")]
            args += [a for d in sorted({d for n, _ in live for d in probes[n].get("also", ())}) for a in ("--def", d)]
            pre = ["--cache", str(cache)] if cache else []
            r = subprocess.run([prog.exe, "verify", *pre, *args, *[names[f] for f in prog.files]], capture_output=True, text=True)
            out = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
            status = {x["def"]: x["status"] for x in out if "def" in x and "status" in x}
            if status:
                cex, sure = collections.Counter(), collections.Counter()
                for x in out:
                    if x.get("severity") == "error" and "counterexample" in x.get("message", ""):
                        n = where.get((x.get("file"), x.get("line")))
                        if n is not None:
                            cex[n] += 1
                            sure[n] += "; counterexample: " in x["message"]
                for n, _ in live:
                    answers[n] = {"status": status.get(f"{probes[n]['unit']}::fits_probe_{n}", "failed"),
                                  "counterexample": cex[n] > 0, "confirmed": sure[n] > 0}
                    for d in probes[n].get("also", ()):
                        answers[n].setdefault("also", {})[d] = status.get(d, "failed")
                break
            bad = {where.get((x.get("file"), x.get("line"))) for x in out if x.get("severity") == "error"} - {None}
            if not bad:
                sys.exit("fits: the program with the probes does not check, and no probe is named:\n" + r.stdout[:2000] + r.stderr[:500])
            for n in bad:
                answers[n] = {"status": "rejected", "counterexample": False}
            live = [x for x in live if x[0] not in bad]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return answers


def verdict(cand_ok, plain, unfolded):
    """The verdict of a candidate from its two probes' answers (each the best
    over the parameter matchings)."""
    if not cand_ok:
        return "unproved", None
    if plain["status"] == "verified":
        return "fits", "as written"
    if unfolded["status"] == "verified":
        return "fits", "unfolded"
    last = unfolded if unfolded["status"] in ("failed",) else plain
    if last["status"] == "rejected" or last["status"] == "not probed":
        return "rejected", None
    return ("misses" if last["counterexample"] else "undecided"), None


def best(answers):
    """Of the answers of the matchings of one candidate: a proved one if any,
    else a checked one (preferring one without a counterexample)."""
    order = {"verified": 0, "failed": 1, "rejected": 2, "not probed": 3}
    return min(answers, key=lambda a: (order[a["status"]], a["counterexample"]))


def ask(prog, reqs):
    """Per requirement: [{def, verdict, by}] over its candidates, by path."""
    probes, plan = [], []
    for q, req in enumerate(reqs):
        for cand, ways, _ in front(prog, req):
            uses = named_specs(prog, req, cand)
            for kind in ("plain", "unfolded"):
                for way in ways:
                    n = len(probes)
                    probes.append({"unit": req["unit"], "extra": req.get("extra", ""),
                                   "text": probe_text(n, req, cand, way, uses if kind == "unfolded" else [])})
                    plan.append((q, cand["path"], kind))
    answers = run_probes(prog, probes)
    per = collections.defaultdict(lambda: collections.defaultdict(list))
    for (q, path, kind), a in zip(plan, answers):
        per[(q, path)][kind].append(a)
    out = [[] for _ in reqs]
    for (q, path), kinds in sorted(per.items()):
        ok = prog.by_path[path]["status"] in ("verified", "none")
        v, by = verdict(ok, best(kinds["plain"]), best(kinds["unfolded"]))
        out[q].append({"def": path, "verdict": v, "by": by})
    return out, len(probes)


# The questions of the measure: four conditions per definition D.

def added_requires(req):
    """One clause over the first parameter that has a range to bound."""
    for name, t in req["params"]:
        t = t.strip()
        if t in INTS:
            return f"{name} <= 100"
        if t.startswith(("&[", "&mut [", "Vec<", "&Vec<", "&mut Vec<")) or t in ("&str", "String", "&String"):
            return f"{name}.len() <= 100"
    return None


def spec_copy(prog, req):
    """The text of a copy, under a new name, of the first spec fn of D's own
    unit that D's contract names, and the contract with the name replaced."""
    for clause in req["requires"] + req["ensures"]:
        for m in re.finditer(r"(?<![A-Za-z_0-9:])([a-z_][A-Za-z_0-9]*)\s*\(", clause):
            path = f"{req['unit']}::{m.group(1)}"
            row = prog.by_path.get(path)
            if not row or row["def_kind"] != "spec fn":
                continue
            f = prog.file_of(row)
            if f is None:
                continue
            lines = prog.src[f].split("\n")
            body = across.body_of(lines, row["line"])
            if body is None:
                continue
            old, new = m.group(1), m.group(1) + "__v"
            if re.search(rf"\b{new}\b", prog.src[f]):
                continue
            ren = lambda t: re.sub(rf"(?<![A-Za-z_0-9:]){old}(?=\s*\()", new, t)
            head = []
            k = row["line"] - 1
            while not lines[k].rstrip().endswith("{") and not lines[k].strip().startswith("{"):
                head.append(lines[k])
                k += 1
            if lines[k].rstrip().endswith("{") and not lines[k].strip().startswith("{"):
                head.append(lines[k].rstrip()[:-1].rstrip())
            head[0] = head[0].replace(f"fn {old}", f"fn {new}", 1)
            text = "\n".join(head) + "\n    {" + ren(body) + "}\n"
            return path, new, text, ren
    return None


def questions(prog, row):
    """The questions of conditions (b), (c), (d) about the definition of
    `row`, each {cond, what, req}."""
    base = requirement(prog, row)
    out = []
    if len(base["ensures"]) > 1:
        for k, e in enumerate(base["ensures"]):
            req = dict(base, ensures=base["ensures"][:k] + base["ensures"][k + 1:])
            out.append({"cond": "b", "what": f"without ensures `{e}`", "req": req})
    clause = added_requires(base)
    if clause:
        out.append({"cond": "b", "what": f"with requires `{clause}`", "req": dict(base, requires=base["requires"] + [clause])})
    if len(base["params"]) > 1:
        out.append({"cond": "c", "what": "parameters reversed", "req": dict(base, params=base["params"][::-1])})
    copy = spec_copy(prog, base)
    if copy:
        path, new, text, ren = copy
        req = dict(base, requires=[ren(e) for e in base["requires"]], ensures=[ren(e) for e in base["ensures"]],
                   extra=text, new_specs={f"{base['unit']}::{new}"})
        out.append({"cond": "d", "what": f"`{path}` as its copy `{new}`", "req": req})
    return out


def mutants(prog, row, sample=False):
    """Condition (a): per body mutation of D, whether the gate rejects the
    mutant and what a probe of D's contract over a call of it is given.
    With `sample`, the mutants are taken by site number and the rows end at
    the first one the gate rejects: that one is the definition's sample, and
    the rows before it are mutants the gate did not reject."""
    path = row["path"]
    f = prog.file_of(row)
    r = subprocess.run([prog.exe, "mutate", "--def", path, *prog.files], capture_output=True, text=True)
    out = []
    base = requirement(prog, row)
    ms = [m for m in map(json.loads, r.stdout.splitlines()) if "text" in m]
    if sample:
        ms.sort(key=lambda m: m["site"])
    for m in ms:
        cand = prog.shape(row)
        way = tuple(range(len(base["params"])))
        answers = []
        for uses in ([], named_specs(prog, base, cand)):
            p = {"unit": base["unit"], "text": probe_text(0, base, cand, way, uses), "also": [path]}
            answers.append(run_probes(prog, [p], replace={f: m["text"]})[0])
        mutant = answers[0].get("also", {}).get(path, "rejected")
        v, by = verdict(mutant in ("verified", "none"), answers[0], answers[1])
        out.append({"cond": "a", "what": f"site {m['site']}: `{m['before']}` -> `{m['after']}`", "mutant": mutant, "verdict": v, "by": by})
        if sample and mutant == "failed":
            break
    return out


def programs(root, packages, cache):
    exe = os.environ.get("BMB", str(root / "target/release/bmb"))
    port = sorted((root / "selfhost").glob("*.bmb"))
    pk = sorted(f for p in sorted((packages / "packages").iterdir()) for f in (p / "src").glob("*.bmb"))
    yield "port and packages", lambda: Program(exe, port + pk, cache)
    for f in sorted((root / "lib/std").glob("*.bmb")):
        yield f"std {f.stem}", (lambda f=f: Program(exe, [f]))


def eligible(prog):
    """The definitions asked about: executable, in a file of the program,
    proved, with an `ensures` clause other than `true`, not a method."""
    out = []
    for c in prog.fns:
        row = c["row"]
        if prog.file_of(row) is None or row["status"] != "verified":
            continue
        if not any(e.strip() != "true" for e in row["ensures"]):
            continue
        if c["path"] != f"{c['unit']}::{c['name']}" or any(n == "self" for n, _ in c["params"]):
            continue
        out.append(row)
    return out


def group_of(prog, row):
    f = prog.file_of(row)
    if "/selfhost/" in f:
        return "port"
    return "std" if "/lib/std/" in f else "packages"


def main(argv):
    if len(argv) < 4 or argv[1] not in ("materials", "questions", "ask"):
        sys.exit(__doc__)
    root, packages = Path(argv[2]).resolve(), Path(argv[3]).resolve()
    rest = argv[4:]
    out_path = Path(rest.pop(0)) if argv[1] == "ask" else None
    only, limit, sample = set(), None, False
    while rest:
        flag = rest.pop(0)
        if flag == "--def":
            only.add(rest.pop(0))
        elif flag == "--limit":
            limit = int(rest.pop(0))
        elif flag == "--sample" and argv[1] == "ask":
            sample = True
        else:
            sys.exit(__doc__)
    cache = Path(os.environ.get("BMB_CACHE", str(root / "target/port-proof")))
    totals = collections.Counter()
    rows = []
    t0 = os.times()
    for name, make in programs(root, packages, cache):
        prog = make()
        ds = eligible(prog)
        for row in ds:
            totals[group_of(prog, row)] += 1
        if argv[1] == "materials":
            continue
        ds = [r for r in ds if not only or r["path"] in only or f"std::{r['path']}" in only]
        if limit is not None:
            ds = ds[: max(0, limit - totals["asked"])]
        totals["asked"] += len(ds)
        if not ds:
            continue
        qs = [(row, q) for row in ds for q in questions(prog, row)]
        if argv[1] == "questions":
            for row, q in qs:
                print(json.dumps({"program": name, "def": row["path"], "cond": q["cond"], "what": q["what"],
                                  "requires": q["req"]["requires"], "ensures": q["req"]["ensures"],
                                  "params": q["req"]["params"], "candidates": len(front(prog, q["req"]))}, ensure_ascii=False))
            continue
        answers, n = ask(prog, [q["req"] for _, q in qs])
        totals["probes"] += n
        for (row, q), a in zip(qs, answers):
            mine = next((x for x in a if x["def"] == row["path"]), None)
            rows.append({"program": name, "group": group_of(prog, row), "def": row["path"], "cond": q["cond"], "what": q["what"],
                         "found": bool(mine and mine["verdict"] == "fits"), "own": mine, "candidates": a})
        for row in ds:
            for m in mutants(prog, row, sample):
                totals["probes"] += 2
                rows.append(dict(m, program=name, group=group_of(prog, row), **{"def": row["path"]}))
    if argv[1] == "materials":
        print(json.dumps({k: totals[k] for k in ("std", "packages", "port")}))
        return 0
    if argv[1] == "questions":
        return 0
    t1 = os.times()
    cpu = (t1.children_user + t1.children_system) - (t0.children_user + t0.children_system)
    with open(out_path, "w", encoding="utf-8") as h:
        for r in rows:
            h.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(summary(rows, totals, cpu, t1.elapsed - t0.elapsed), indent=1))
    return 0


def summary(rows, totals, cpu, wall):
    out = {"definitions": totals["asked"], "probes": totals["probes"], "cpu_s": round(cpu, 1), "wall_s": round(wall, 1), "conditions": {}}
    for cond in "abcd":
        rs = [r for r in rows if r["cond"] == cond]
        if cond == "a":
            rejected = [r for r in rs if r["mutant"] == "failed"]
            out["conditions"]["a"] = {"mutants": len(rs), "rejected_by_the_gate": len(rejected),
                                      "verdicts": dict(collections.Counter(r["verdict"] for r in rejected)),
                                      "wrong_passes": sum(r["verdict"] == "fits" for r in rejected)}
        else:
            out["conditions"][cond] = {
                "questions": len(rs), "found": sum(r["found"] for r in rs),
                "own_verdicts": dict(collections.Counter((r["own"] or {"verdict": "not a candidate"})["verdict"] for r in rs)),
                "by": dict(collections.Counter(r["own"]["by"] for r in rs if r["found"])),
                "candidates": sum(len(r["candidates"]) for r in rs),
                "others_that_fit": sum(1 for r in rs for c in r["candidates"] if c["verdict"] == "fits" and c["def"] != r["def"]),
            }
    return out


if __name__ == "__main__":
    sys.exit(main(sys.argv))
