#!/usr/bin/env python3
"""Slice size per definition (the packet an agent reads to change one definition).

  slices.py run --out F.jsonl [--program NAME=DIR]... [--bnb WORK --sizes 1000 10000]
      For every definition of each program: the bytes of `query slice DEF`
      through one `bmb mcp` server per program (no window), with the bytes of
      the file the definition is in and of the whole program. --program names
      a directory of .bmb files (searched recursively). --bnb generates the
      workspace of each size with gen.py (default parameters, seed 1) under
      WORK and its Rust twin (bench/bnb/twin.py), and records for each
      definition the bytes of the twin's file of the same unit.
      One JSON line per definition, then one `summary` line per program.

  slices.py table F.jsonl   the Markdown tables: per program the median, p90
      and maximum of the slice bytes and of slice bytes over file bytes; for
      the BNB sizes, the definitions of the smaller size whose neighbourhood
      is the same in the larger one (every unit but the last `window`,
      gen.py), compared byte for byte.

The binary is $BMB. Python 3 standard library only.
"""
import argparse
import json
import math
import os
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


def definitions(root):
    """(path, kind, file) of every definition, from the L1 map."""
    p = subprocess.run([BMB, "map", "L1"] + files_of(root), capture_output=True, text=True)
    out = []
    for line in p.stdout.splitlines():
        r = json.loads(line)
        if r.get("level") == "L1" and "def_kind" in r and "file" in r:
            out.append((r["path"], r["def_kind"], r["file"]))
    if not out:
        sys.exit(f"slices.py: no definitions in {root}: {p.stdout[:300]}{p.stderr[:300]}")
    return out


def measure(name, root, twin=None):
    size = {f: os.path.getsize(f) for f in files_of(root)}
    # The map also lists the standard library's definitions the program uses; they are not the program's.
    defs = [d for d in definitions(root) if d[2] in size]
    total = sum(size.values())
    s = Mcp(root)
    rows = []
    for path, kind, file in defs:
        err, text = s.call("query", {"name": "slice", "args": [path]})
        r = {"program": name, "path": path, "def_kind": kind, "file": os.path.relpath(file, root),
             "file_bytes": size[file], "program_bytes": total}
        if err:
            r["no_slice"] = text[:120]
        else:
            r["slice_bytes"] = len(text.encode("utf-8"))
        if twin:
            t = os.path.join(twin, "src", os.path.basename(file)[:-4] + ".rs")
            r["twin_file_bytes"] = os.path.getsize(t) if os.path.isfile(t) else None
        rows.append(r)
    s.close()
    return rows


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, math.ceil(p * len(xs)) - 1)] if xs else None


def summary(name, rows):
    b = [r["slice_bytes"] for r in rows if "slice_bytes" in r]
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

    for spec in a.program:
        name, root = spec.split("=", 1)
        emit(name, measure(name, os.path.abspath(root)))
    for n in a.sizes if a.bnb else []:
        d = os.path.join(os.path.abspath(a.bnb), f"n{n:05d}")
        t = os.path.join(os.path.abspath(a.bnb), f"r{n:05d}")
        subprocess.run([sys.executable, os.path.join(HERE, "gen.py"), d, "--defs", str(n)], check=True,
                       capture_output=True)
        subprocess.run([sys.executable, os.path.join(HERE, "..", "bnb", "twin.py"), t, "--defs", str(n)],
                       check=True, capture_output=True)
        emit(f"bnb-{n}", measure(f"bnb-{n}", d, t))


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


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--program", action="append", default=[])
    r.add_argument("--bnb")
    r.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000])
    t = sub.add_parser("table")
    t.add_argument("file")
    a = ap.parse_args()
    {"run": cmd_run, "table": cmd_table}[a.cmd](a)


if __name__ == "__main__":
    main()
