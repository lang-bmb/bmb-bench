#!/usr/bin/env python3
"""Wall-clock from one edit to the verdict of `bmb verify --cache`.

  ttv.py prepare --bmb BMB --src DIR --work W [--port-proof SCRIPT]
      Copies the .bmb files of DIR to W/src and proves them from nothing in W, which makes W/cache
      (with SCRIPT, in parallel by it; without, one `verify --cache`).
  ttv.py run --bmb BMB --work W --out rows.jsonl [--per-kind 10] [--reps 3] [--floor 5]
      Measures the floor (no edit), then picks sites for each kind of edit and measures each site reps times.
  ttv.py table rows.jsonl

One measurement: a fresh copy of W/cache is made, the edit is put into one file of W/src (and taken out after),
and `BMB verify --cache <copy> --stats <file> src/*.bmb` is timed in W from start to exit on the monotonic clock.
Standard library only.
"""
import argparse
import glob
import gzip
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time

FN = re.compile(r"^( +)fn (\w+)\(.*\{$")           # an executable function with a one-line head (not spec fn, proof fn)
STRUCT = re.compile(r"^( +)struct (\w+)(<[^>]*>)? \{ (.*) \}$")


def split_top(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def candidates(src):
    """For each kind, a list of (file, line number, name, edited lines). By file name, then in order within a file."""
    out = {"body": [], "contract": [], "type": []}
    for f in sorted(glob.glob(os.path.join(src, "*.bmb"))):
        lines = open(f, encoding="utf-8").read().split("\n")
        for i, l in enumerate(lines):
            m = FN.match(l)
            if m:
                ind = m.group(1)
                out["body"].append((f, i, m.group(2), [l, ind + "    let edit_probe_: bool = true;"]))
                out["contract"].append((f, i, m.group(2), [l[:-2], ind + "    requires true,", ind + "{"]))
            m = STRUCT.match(l)
            if m:
                fields = split_top(m.group(4))
                if len(fields) >= 2 and fields[0] != fields[1]:
                    fields[0], fields[1] = fields[1], fields[0]
                    out["type"].append((f, i, m.group(2),
                                        [f"{m.group(1)}struct {m.group(2)}{m.group(3) or ''} {{ {', '.join(fields)} }}"]))
    return out


class Edit:
    def __init__(self, cand):
        self.file, self.line, self.name, self.new = cand
        self.old = open(self.file, encoding="utf-8").read()

    def apply(self):
        lines = self.old.split("\n")
        lines[self.line:self.line + 1] = self.new
        open(self.file, "w", encoding="utf-8").write("\n".join(lines))

    def restore(self):
        open(self.file, "w", encoding="utf-8").write(self.old)


def sources(work):
    return sorted(os.path.relpath(f, work) for f in glob.glob(os.path.join(work, "src", "*.bmb")))


def checks(bmb, work):
    p = subprocess.run([bmb, "check"] + sources(work), cwd=work, capture_output=True, text=True)
    return p.returncode == 0 and '"severity":"error"' not in p.stdout


def once(bmb, work):
    c = os.path.join(work, "cache-run")
    shutil.rmtree(c, ignore_errors=True)
    shutil.copytree(os.path.join(work, "cache"), c)
    stats = os.path.join(work, "stats.json")
    if os.path.exists(stats):
        os.remove(stats)
    with open(os.path.join(work, "out.jsonl"), "w") as out:
        t = time.perf_counter()
        p = subprocess.run([bmb, "verify", "--cache", c, "--stats", stats] + sources(work), cwd=work,
                           stdout=out, stderr=subprocess.DEVNULL)
        wall = time.perf_counter() - t
    rows = [json.loads(x) for x in open(os.path.join(work, "out.jsonl")) if x.startswith('{"def"')]
    st = json.load(open(stats)) if os.path.exists(stats) else None
    return {"wall_s": round(wall, 3), "exit": p.returncode, "defs": len(rows),
            "verified": sum(r["status"] == "verified" for r in rows),
            "rlimit": sum(r.get("rlimit", 0) for r in rows), "stats": st}


def cmd_prepare(a):
    os.makedirs(os.path.join(a.work, "src"), exist_ok=True)
    for f in glob.glob(os.path.join(a.src, "*.bmb")):
        shutil.copy(f, os.path.join(a.work, "src"))
    shutil.rmtree(os.path.join(a.work, "cache"), ignore_errors=True)
    if a.port_proof:
        subprocess.run([sys.executable, a.port_proof, "--bmb", a.bmb, "cache"] + sources(a.work), cwd=a.work,
                       check=True, stdout=subprocess.DEVNULL)
    p = subprocess.run([a.bmb, "verify", "--cache", "cache"] + sources(a.work), cwd=a.work, capture_output=True, text=True)
    rows = [x for x in p.stdout.splitlines() if x.startswith('{"def"')]
    print(json.dumps({"prepared": len(rows), "verified": sum('"status":"verified"' in x for x in rows), "exit": p.returncode}))


def cmd_run(a):
    out = open(a.out, "a", encoding="utf-8")

    def emit(r):
        r["load"] = os.getloadavg()[0]
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
        out.flush()
        print(json.dumps({k: v for k, v in r.items() if k != "stats"}, ensure_ascii=False), flush=True)

    emit({"kind": "start", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "bmb": a.bmb})
    for k in range(a.floor):
        emit({"kind": "floor", "rep": k, **once(a.bmb, a.work)})
    cands = candidates(os.path.join(a.work, "src"))
    for kind in ("body", "contract", "type"):
        cs = cands[kind]
        step = max(1, len(cs) // a.per_kind)
        taken = 0
        for slot in range(a.per_kind):
            i = slot * step
            e = None
            # A candidate that does not pass the type check gives way to the next one (up to the start of the next site).
            while i < min(len(cs), (slot + 1) * step):
                e = Edit(cs[i])
                e.apply()
                ok = checks(a.bmb, a.work)
                if ok:
                    break
                e.restore()
                emit({"kind": kind, "skipped": os.path.basename(cs[i][0]) + ":" + cs[i][2]})
                e = None
                i += 1
            if e is None:
                continue
            taken += 1
            for rep in range(a.reps):
                emit({"kind": kind, "candidates": len(cs), "index": i, "file": os.path.basename(e.file),
                      "name": e.name, "rep": rep, **once(a.bmb, a.work)})
            e.restore()
    emit({"kind": "end", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


def reproved(r):
    """The number of definitions encoded again (whose verdict did not come from the cache): `encoded` of `--stats`."""
    st = r.get("stats") or {}
    return len(st["encoded"]) if "encoded" in st else None


def spearman(xs, ys):
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = rank(xs), rank(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


def cmd_table(a):
    op = gzip.open if a.file.endswith(".gz") else open
    rows = [json.loads(x) for x in op(a.file, "rt", encoding="utf-8")]
    floor = [r["wall_s"] for r in rows if r["kind"] == "floor"]
    fm = statistics.median(floor)
    print(f"floor (no edit), {len(floor)} runs: median {fm:.2f}s, min {min(floor):.2f}s, max {max(floor):.2f}s")
    print()
    print("| Kind | Sites | Median s | Times the floor | Min | Max | Median spread within a site | Definitions proved again (median, max) | Sites whose verdict broke |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    pts = []
    spreads_all = []
    for kind in ("body", "contract", "type", "type+fix"):
        sites = {}
        for r in rows:
            if r["kind"] == kind and "wall_s" in r:
                sites.setdefault((r["file"], r["name"], r["index"]), []).append(r)
        broken = [s for s, rs in sites.items() if any(r["verified"] != r["defs"] for r in rs)]
        good = {s: rs for s, rs in sites.items() if s not in broken}
        if not good:
            print(f"| {kind} | 0 | | | | | | | {len(broken)} |")
            continue
        med = [statistics.median(r["wall_s"] for r in rs) for rs in good.values()]
        spread = [(max(r["wall_s"] for r in rs) - min(r["wall_s"] for r in rs)) / statistics.median(r["wall_s"] for r in rs)
                  for rs in good.values()]
        spreads_all += spread
        rp = [reproved(rs[0]) for rs in good.values()]
        for m, n in zip(med, rp):
            if n is not None:
                pts.append((n, m))
        rps = [x for x in rp if x is not None]
        rp_text = f"{statistics.median(rps):.0f}, {max(rps)}" if rps else "?"
        print(f"| {kind} | {len(good)} | {statistics.median(med):.2f} | {statistics.median(med) / fm:.2f} | {min(med):.2f} | "
              f"{max(med):.2f} | {statistics.median(spread):.3f} | {rp_text} | {len(broken)} |")
    print()
    if spreads_all:
        print(f"median spread within a site ((max-min)/median), the three kinds together: {statistics.median(spreads_all):.3f}")
    if len(pts) >= 3:
        print(f"rank correlation of time and definitions proved again (Spearman), {len(pts)} sites: {spearman([p[0] for p in pts], [p[1] for p in pts]):.3f}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--bmb", required=True)
    p.add_argument("--src", required=True)
    p.add_argument("--work", required=True)
    p.add_argument("--port-proof")
    r = sub.add_parser("run")
    r.add_argument("--bmb", required=True)
    r.add_argument("--work", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--per-kind", type=int, default=10)
    r.add_argument("--reps", type=int, default=3)
    r.add_argument("--floor", type=int, default=5)
    t = sub.add_parser("table")
    t.add_argument("file")
    a = ap.parse_args()
    {"prepare": cmd_prepare, "run": cmd_run, "table": cmd_table}[a.cmd](a)


if __name__ == "__main__":
    main()
