#!/usr/bin/env python3
"""Slice size per definition (the packet an agent reads to change one definition).

  slices.py run --out F.jsonl --work W [--program NAME=DIR]... [--bnb WORK --sizes 1000 10000]
      For every definition of each program: the bytes of `query slice DEF`
      through one `bmb mcp` server per program (no window), with the bytes of
      the file the definition is in and of the whole program. --program names
      a package (a directory with src/) or a directory of .bmb files, and after
      `+` the packages it depends on; their sources are copied to W as one
      workspace and only the first one's definitions are measured. The definitions are the L0 rows of the
      server's `query units` that are not the standard library's. --bnb generates the
      workspace of each size with gen.py (default parameters, seed 1) under
      WORK and its Rust twin (bench/bnb/twin.py), and records for each
      definition the bytes of the twin's file of the same unit.
      One JSON line per definition, then one `summary` line per program.

  slices.py kinds F.jsonl [--window 32768]
      Per program, the slice bytes of the functions (fn, spec fn, proof fn)
      and of the other declarations (types, traits, constants) apart: how many have a
      slice, the median, p90 and maximum, and how many are over the window.

  slices.py compare BEFORE.jsonl AFTER.jsonl
      The definitions with a slice in both: how many differ in bytes or in
      the digest of the text (`slice_sha`), and the definitions that have a
      slice in one file only, by kind.

  slices.py windows F.jsonl --root DIR [--window 32768]
      For each definition of F whose slice is over the window: reads it with
      `bmb query --budget WINDOW --offset K slice DEF` from K = 1 until no
      `truncated` row is left, and reports the pages, the largest page, and
      whether the rows read in pages are the rows of the whole answer.

  slices.py table F.jsonl   the Markdown tables: per program the median, p90
      and maximum of the slice bytes and of slice bytes over file bytes; for
      the BNB sizes, the definitions of the smaller size whose neighbourhood
      is the same in the larger one (every unit but the last `window`,
      gen.py), compared byte for byte.

The binary is $BMB. Python 3 standard library only.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen  # noqa: E402

BMB = os.environ.get("BMB", "bmb")
WINDOW = 3  # gen.py --window: unit U calls units U-window..U


class Mcp:
    def __init__(self, root):
        self.p = subprocess.Popen([BMB, "mcp", root], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, encoding="utf-8")
        self.id = 0
        self.rpc("initialize", {})

    def rpc(self, method, params):
        self.id += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.id, "method": method, "params": params}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, tool, args):
        r = self.rpc("tools/call", {"name": tool, "arguments": args})["result"]
        return r["isError"], r["content"][0]["text"]

    def close(self):
        self.p.stdin.close()
        self.p.wait()


def files_of(root):
    out = []
    for d, _, fs in os.walk(root):
        if os.path.basename(d).startswith("."):
            continue
        out += [os.path.join(d, f) for f in fs if f.endswith(".bmb")]
    return sorted(out)


def sources_of(root):
    return files_of(os.path.join(root, "src") if os.path.isdir(os.path.join(root, "src")) else root)


def workspace_of(name, roots, work):
    """The workspace directory the server reads (a directory with src/; it refuses symbolic links): a copy of the
    sources of ROOTS, the program first and then the packages it depends on. Returns it with the program's own files."""
    ws = os.path.join(work, "ws-" + name)
    shutil.rmtree(ws, ignore_errors=True)
    os.makedirs(os.path.join(ws, "src"))
    for root in roots:
        for f in sources_of(root):
            shutil.copy(f, os.path.join(ws, "src", os.path.basename(f)))
    return ws, {os.path.basename(f) for f in sources_of(roots[0])}


def unit_file(path):
    """The file of a definition's unit: the first segment of its path (`<a::T as b::Tr>::f` is in a's file)."""
    return path.lstrip("<").split("::", 1)[0] + ".bmb"


def measure(name, roots, work, twin=None):
    ws, own = workspace_of(name, roots, work)
    src = os.path.join(ws, "src")
    size = {os.path.basename(f): os.path.getsize(f) for f in files_of(src) if os.path.basename(f) in own}
    total = sum(size.values())
    s = Mcp(ws)
    err, text = s.call("query", {"name": "units", "args": []})
    if err:
        sys.exit(f"slices.py: {name}: {text[:300]}")
    # The L0 rows of the program's own definitions; the standard library's carry `library`.
    defs = [(r["path"], r["def_kind"]) for r in map(json.loads, text.splitlines())
            if r.get("kind") == "def" and "library" not in r and unit_file(r["path"]) in own]
    if not defs:
        sys.exit(f"slices.py: no definitions in {roots[0]}")
    rows = []
    for path, kind in defs:
        err, text = s.call("query", {"name": "slice", "args": [path]})
        file = unit_file(path)
        r = {"program": name, "path": path, "def_kind": kind, "file": file,
             "file_bytes": size.get(file), "program_bytes": total}
        if err:
            r["no_slice"] = text[:120]
        else:
            r["slice_bytes"] = len(text.encode("utf-8"))
            r["slice_sha"] = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        if twin:
            t = os.path.join(twin, "src", file[:-4] + ".rs")
            r["twin_file_bytes"] = os.path.getsize(t) if os.path.isfile(t) else None
        rows.append(r)
    s.close()
    return rows


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, math.ceil(p * len(xs)) - 1)] if xs else None


def summary(name, rows):
    b = [r["slice_bytes"] for r in rows if "slice_bytes" in r and r["file_bytes"]]
    ratio = [r["slice_bytes"] / r["file_bytes"] for r in rows if "slice_bytes" in r]
    return {"summary": name, "definitions": len(rows), "with_slice": len(b),
            "program_bytes": rows[0]["program_bytes"], "files": len({r["file"] for r in rows}),
            "median": statistics.median(b), "p90": pct(b, 0.9), "max": max(b),
            "ratio_median": round(statistics.median(ratio), 4), "ratio_p90": round(pct(ratio, 0.9), 4),
            "larger_than_file": sum(x > 1 for x in ratio)}


def cmd_run(a):
    out = open(a.out, "w", encoding="utf-8")

    def emit(name, rows):
        for r in rows:
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
        s = summary(name, rows)
        out.write(json.dumps(s) + "\n")
        out.flush()
        print(json.dumps(s), flush=True)

    work = os.path.abspath(a.work)
    os.makedirs(work, exist_ok=True)
    for spec in a.program:
        name, root = spec.split("=", 1)
        emit(name, measure(name, [os.path.abspath(r) for r in root.split("+")], work))
    for n in a.sizes if a.bnb else []:
        d = os.path.join(os.path.abspath(a.bnb), f"n{n:05d}")
        t = os.path.join(os.path.abspath(a.bnb), f"r{n:05d}")
        subprocess.run([sys.executable, os.path.join(HERE, "gen.py"), d, "--defs", str(n)], check=True,
                       capture_output=True)
        subprocess.run([sys.executable, os.path.join(HERE, "..", "bnb", "twin.py"), t, "--defs", str(n)],
                       check=True, capture_output=True)
        emit(f"bnb-{n}", measure(f"bnb-{n}", [d], work, t))


def cmd_table(a):
    rows = [json.loads(x) for x in open(a.file, encoding="utf-8")]
    sums = [r for r in rows if "summary" in r]
    print("| Program | Bytes | Definitions | With a slice | Median | p90 | Max | Slice/file median | p90 | Larger than its file |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for s in sums:
        print(f"| {s['summary']} | {s['program_bytes']:,} | {s['definitions']:,} | {s['with_slice']:,} | {s['median']:,.0f} | "
              f"{s['p90']:,} | {s['max']:,} | {s['ratio_median']} | {s['ratio_p90']} | {s['larger_than_file']} |")
    bnb = sorted({r["program"] for r in rows if r.get("program", "").startswith("bnb-")}, key=lambda x: int(x[4:]))
    if len(bnb) >= 2:
        small, large = bnb[0], bnb[-1]
        by = {p: {r["path"]: r for r in rows if r.get("program") == p and "slice_bytes" in r} for p in (small, large)}
        units = sorted({int(p.split("::")[0][1:]) for p in by[small]})
        kept = set(units[:-WINDOW])
        same = [p for p in by[small] if int(p.split("::")[0][1:]) in kept and p in by[large]]
        differ = [p for p in same if by[small][p]["slice_bytes"] != by[large][p]["slice_bytes"]]
        ratios = [by[large][p]["slice_bytes"] / by[small][p]["slice_bytes"] for p in same]
        print()
        print(f"{small} against {large}: {len(same):,} definitions with the same neighbourhood "
              f"(units m{min(kept)}..m{max(kept)}); {len(differ)} differ in bytes; "
              f"ratio min {min(ratios):.4f}, median {statistics.median(ratios):.4f}, max {max(ratios):.4f}.")
        for p in differ[:20]:
            print(f"- `{p}`: {by[small][p]['slice_bytes']} against {by[large][p]['slice_bytes']}")
        tw = {p: statistics.median([r["slice_bytes"] / r["twin_file_bytes"] for r in by[p].values() if r.get("twin_file_bytes")])
              for p in (small, large)}
        print(f"Slice bytes over the Rust twin's file bytes, median: {small} {tw[small]:.4f}, {large} {tw[large]:.4f}.")


FUNCTIONS = ("fn", "spec fn", "proof fn")


def cmd_kinds(a):
    rows = [json.loads(x) for x in open(a.file, encoding="utf-8")]
    print(f"| Program | Kind | Definitions | With a slice | Median | p90 | Max | Over {a.window:,} |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for prog in dict.fromkeys(r["program"] for r in rows if "program" in r):
        for label, pick in (("functions", lambda k: k in FUNCTIONS), ("declarations", lambda k: k not in FUNCTIONS)):
            rs = [r for r in rows if r.get("program") == prog and pick(r["def_kind"])]
            b = [r["slice_bytes"] for r in rs if "slice_bytes" in r]
            if not rs:
                continue
            if b:
                print(f"| {prog} | {label} | {len(rs):,} | {len(b):,} | {statistics.median(b):,.0f} | {pct(b, 0.9):,} | "
                      f"{max(b):,} | {sum(x > a.window for x in b)} |")
            else:
                print(f"| {prog} | {label} | {len(rs):,} | 0 | | | | |")


def cmd_compare(a):
    def load(f):
        return {(r["program"], r["path"]): r for r in map(json.loads, open(f, encoding="utf-8")) if "program" in r}
    x, y = load(a.before), load(a.after)
    both = [k for k in x if k in y and "slice_bytes" in x[k] and "slice_bytes" in y[k]]
    differ = [k for k in both if x[k]["slice_bytes"] != y[k]["slice_bytes"] or x[k].get("slice_sha") != y[k].get("slice_sha")]
    print(f"{len(both):,} definitions with a slice in both; {len(differ)} differ in bytes or in the digest of the text.")
    for k in differ[:20]:
        print(f"- `{k[1]}` ({k[0]}): {x[k]['slice_bytes']} against {y[k]['slice_bytes']}")
    for name, p, q in (("only in the second", y, x), ("only in the first", x, y)):
        only = [k for k in p if "slice_bytes" in p[k] and "slice_bytes" not in q.get(k, {})]
        kinds = {}
        for k in only:
            kinds[p[k]["def_kind"]] = kinds.get(p[k]["def_kind"], 0) + 1
        print(f"With a slice {name}: {len(only):,} {json.dumps(kinds, sort_keys=True)}")
    for name, p in (("first", x), ("second", y)):
        print(f"Without a slice in the {name}: {sum('slice_bytes' not in r for r in p.values()):,} of {len(p):,}")


def cmd_windows(a):
    rows = [json.loads(x) for x in open(a.file, encoding="utf-8")]
    files = sources_of(os.path.abspath(a.root))
    big = [r for r in rows if r.get("slice_bytes", 0) > a.window]
    print(f"| Definition | Kind | Whole answer | Rows | Pages | Largest page | Pages over {a.window:,} | Same rows |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in big:
        def ask(extra):
            p = subprocess.run([BMB, "query"] + extra + ["slice", r["path"], "--"] + files, capture_output=True,
                               text=True, encoding="utf-8")
            return [x for x in p.stdout.splitlines() if x.strip()]
        whole = [x for x in ask([]) if '"schema"' not in x]
        pages, got, k = [], [], 1
        while k is not None and len(pages) < 10000:
            page = ask(["--budget", str(a.window), "--offset", str(k)])
            body = [x for x in page if '"schema"' not in x and '"truncated"' not in x]
            cut = [json.loads(x) for x in page if '"truncated"' in x]
            pages.append(sum(len(x.encode("utf-8")) + 1 for x in page))
            got += body
            k = cut[0].get("next") if cut and body else None
        print(f"| `{r['path']}` | {r['def_kind']} | {r['slice_bytes']:,} | {len(whole)} | {len(pages)} | {max(pages):,} | "
              f"{sum(x > a.window for x in pages)} | {'yes' if got == whole else 'no'} |")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--program", action="append", default=[])
    r.add_argument("--work", required=True)
    r.add_argument("--bnb")
    r.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000])
    t = sub.add_parser("table")
    t.add_argument("file")
    k = sub.add_parser("kinds")
    k.add_argument("file")
    k.add_argument("--window", type=int, default=32768)
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    w = sub.add_parser("windows")
    w.add_argument("file")
    w.add_argument("--root", required=True)
    w.add_argument("--window", type=int, default=32768)
    a = ap.parse_args()
    {"run": cmd_run, "table": cmd_table, "kinds": cmd_kinds, "compare": cmd_compare, "windows": cmd_windows}[a.cmd](a)


if __name__ == "__main__":
    main()
