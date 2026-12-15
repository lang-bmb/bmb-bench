#!/usr/bin/env python3
"""Definitions of the same nameless form across programs (README.md, "Across
programs"). No model, no probe: only the identity the compiler gives each
definition (`id` of `bmb map L1`, the value `bmb query duplicates` groups by).

    across.py count LANG_BMB BMB_PACKAGES OUT.json
    across.py report OUT.json

Seven programs: the port (LANG_BMB/selfhost), the standard library
(LANG_BMB/lib/std, each unit file asked on its own and the answers joined),
and the five packages of BMB_PACKAGES (packages/*/src). A program's own
definitions are those of its own files: what a standard-library unit or
another package brings along is not counted as the program's.

`count` reads BMB (default LANG_BMB/target/release/bmb) and BMB_CACHE (a
proof cache of the port, default LANG_BMB/target/port-proof; it is copied,
not written: the L1 rows of the port carry its proof status, which this count
does not read).
"""
import collections
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KINDS = ("fn", "spec fn", "proof fn", "type")
CALLS = ("calls", "spec_calls", "proof_calls")


def body_of(lines, line):
    """The text between the braces of the body of the definition declared at
    `line` (1-based) of a file in normal form; None when it has none (a type).

    The body opens at the `{` that ends the declaring line, or on the first
    later line that starts with `{` at the declaration's indentation (after
    the contract clauses, which may hold braces of their own)."""
    first = lines[line - 1]
    if first.lstrip().split(" ", 1)[0] not in ("fn", "spec", "proof", "pub"):
        return None
    indent = len(first) - len(first.lstrip())
    k = line - 1
    if first.rstrip().endswith("{"):
        col = len(first.rstrip()) - 1
    else:
        k += 1
        while k < len(lines) and not (lines[k].startswith(" " * indent + "{")):
            if lines[k].strip() and len(lines[k]) - len(lines[k].lstrip()) <= indent:
                return None  # the next declaration: no body (a trait's signature)
            k += 1
        if k == len(lines):
            return None
        col = indent
    text = "\n".join([lines[k][col:]] + lines[k + 1:])
    depth, j, quote = 0, 0, None
    while j < len(text):
        ch = text[j]
        if quote:
            if ch == "\\":
                j += 1
            elif ch == quote:
                quote = None
        elif ch == '"':
            quote = ch
        elif ch == "'" and j + 2 < len(text) and (text[j + 2] == "'" or text[j + 1] == "\\"):
            quote = ch
        elif ch == "/" and text[j:j + 2] == "//":
            j = text.find("\n", j)
            if j < 0:
                break
            continue
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[1:j]
        j += 1
    return None


def trivial(body, callees):
    """One expression (no `;`), calling nothing or one definition."""
    return body is not None and ";" not in body and callees <= 1


def kind_of(def_kind):
    return def_kind if def_kind in ("fn", "spec fn", "proof fn") else "type"


def read_program(exe, files, own, cache=None):
    """The own definitions of the program made of `files`: path, kind, id,
    trivial."""
    files = [str(Path(f).resolve()) for f in files]
    own = {str(Path(f).resolve()) for f in own}
    pre = ["--cache", str(cache)] if cache else []
    r = subprocess.run([exe, "map", *pre, "L1", *files], capture_output=True, text=True)
    rows = [json.loads(x) for x in r.stdout.splitlines()[1:]]
    if not rows:
        sys.exit(f"across: no L1 rows for {files[0]}:\n{r.stdout[:500]}{r.stderr[:500]}")
    r = subprocess.run([exe, "map", "L2", *files], capture_output=True, text=True)
    callees = collections.defaultdict(set)
    for x in map(json.loads, r.stdout.splitlines()[1:]):
        if x.get("kind") in CALLS:
            callees[x["from"]].add(x["to"])
    src = {}
    out = []
    for x in rows:
        if "def_kind" not in x or x.get("library") or str(Path(x["file"]).resolve()) not in own:
            continue
        f = str(Path(x["file"]).resolve())
        if f not in src:
            src[f] = Path(f).read_text(encoding="utf-8").split("\n")
        body = body_of(src[f], x["line"])
        out.append({"path": x["path"], "kind": kind_of(x["def_kind"]), "id": x["id"],
                    "trivial": trivial(body, len(callees[x["path"]]))})
    return out


def count(root: Path, packages: Path, out: Path) -> int:
    exe = os.environ.get("BMB", str(root / "target/release/bmb"))
    work = Path(tempfile.mkdtemp(prefix="across-"))
    cache = work / "cache"
    shutil.copytree(Path(os.environ.get("BMB_CACHE", str(root / "target/port-proof"))), cache)
    programs = {}
    port = sorted((root / "selfhost").glob("*.bmb"))
    programs["port"] = read_program(exe, port, port, cache)
    programs["std"] = []
    for f in sorted((root / "lib/std").glob("*.bmb")):
        programs["std"] += read_program(exe, [f], [f])
    for p in sorted((packages / "packages").iterdir()):
        own = sorted((p / "src").glob("*.bmb"))
        also = sorted((packages / "packages/hex/src").glob("*.bmb")) if p.name == "percent_encoding" else []
        programs[p.name] = read_program(exe, own + also, own)
    shutil.rmtree(work)
    git = lambda d: subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    result = {"lang_bmb": git(root), "bmb_packages": git(packages), "programs": programs}
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(report(result))
    return 0


def tables(programs):
    """The counts of the report from {program: [definition]}."""
    names = list(programs)
    where = collections.defaultdict(set)  # id -> programs
    for n in names:
        for d in programs[n]:
            where[d["id"]].add(n)
    shared_ids = {i for i, ps in where.items() if len(ps) > 1}
    per = {}
    for n in names:
        ds = programs[n]
        shared = [d for d in ds if d["id"] in shared_ids]
        ids = collections.Counter(d["id"] for d in ds)
        per[n] = {
            "defs": len(ds),
            "trivial": sum(d["trivial"] for d in ds),
            "within": sum(1 for d in ds if ids[d["id"]] > 1),
            "shared": len(shared),
            "shared_not_trivial": sum(not d["trivial"] for d in shared),
            "by_kind": {k: [sum(1 for d in shared if d["kind"] == k), sum(1 for d in ds if d["kind"] == k)] for k in KINDS},
            "pairs": {m: sum(1 for d in ds if m in where[d["id"]]) for m in names if m != n},
        }
    groups = [{"id": i, "defs": sorted(f"{n}: {d['path']}" for n in names for d in programs[n] if d["id"] == i),
               "kind": next(d["kind"] for n in names for d in programs[n] if d["id"] == i),
               "trivial": all(d["trivial"] for n in names for d in programs[n] if d["id"] == i)}
              for i in sorted(shared_ids)]
    return per, groups


def verdict(per, names):
    defs = sum(per[n]["defs"] for n in names)
    shared = sum(per[n]["shared"] for n in names)
    hard = sum(per[n]["shared_not_trivial"] for n in names)
    if 10 * shared >= defs and defs:
        word = "overlaps"
        if 20 * hard >= defs:
            word = "overlaps meaningfully"
    elif 20 * hard >= defs and defs:
        word = "overlaps meaningfully"
    else:
        word = "does not overlap on this material"
    return defs, shared, hard, word


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "0/0"


def report(result) -> str:
    programs = result["programs"]
    names = list(programs)
    per, groups = tables(programs)
    L = [f"lang-bmb {result['lang_bmb'][:8]}, bmb-packages {result['bmb_packages'][:7]}.", ""]
    L += ["| Program | Own definitions | of which trivial | Same form within the program | Same form in another program | of which not trivial | fn | spec fn | proof fn | type |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n in names:
        p = per[n]
        kinds = " | ".join(f"{p['by_kind'][k][0]}/{p['by_kind'][k][1]}" for k in KINDS)
        L.append(f"| `{n}` | {p['defs']} | {p['trivial']} | {p['within']} | {pct(p['shared'], p['defs'])} | {pct(p['shared_not_trivial'], p['defs'])} | {kinds} |")
    L += ["", "The kind columns: definitions with the same form in another program / own definitions of the kind.", "",
          "Pairs (the row's own definitions whose form is in the column's program):", "",
          "| | " + " | ".join(f"`{m}`" for m in names) + " |", "| --- |" + " --- |" * len(names)]
    for n in names:
        L.append(f"| `{n}` | " + " | ".join("—" if m == n else str(per[n]["pairs"][m]) for m in names) + " |")
    others = [n for n in names if n != "port"]
    defs, shared, hard, word = verdict(per, others)
    L += ["", f"Forms in two or more programs: {len(groups)}, holding {sum(len(g['defs']) for g in groups)} definitions.", "",
          f"The six programs other than the port: {pct(shared, defs)} of their own definitions have the same form in another program, "
          f"{pct(hard, defs)} without the trivial ones. Lines: 10% and 5%. **{word.capitalize()}.**", "",
          "The forms:", ""]
    for g in groups:
        L.append(f"- {g['kind']}{', trivial' if g['trivial'] else ''}: " + "; ".join(f"`{d}`" for d in g["defs"]))
    return "\n".join(L)


def main(argv):
    if len(argv) == 5 and argv[1] == "count":
        return count(Path(argv[2]).resolve(), Path(argv[3]).resolve(), Path(argv[4]))
    if len(argv) == 3 and argv[1] == "report":
        print(report(json.loads(Path(argv[2]).read_text(encoding="utf-8"))))
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
