#!/usr/bin/env python3
"""The edit of a type declaration, for ttv.py.

Swapping the first two fields of a struct alone passes the type check at no site of the port:
a struct literal names its fields in declaration order (E0434). Here, after the same edit, only the fix the
compiler gives with each E0434 diagnostic (`fix.replacement`) is applied, which puts the literals in order (`bmb fix --write`
is not used: it applies the fixes of other diagnostics too and changes unrelated files). So the edit is "one type
declaration and every place a literal of that type is written". BMB is a wrapper that limits memory and time: a site that hits a limit says so in its row.

  ttv_type.py --bmb BMB --work W --out rows-type.jsonl [--per-kind 10] [--reps 3] [--floor 3]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ttv  # noqa: E402


def reorder(bmb, work, rounds=6):
    """Applies the fixes of E0434 only. One round puts the fixes that do not overlap into each file from the end. Returns how many were applied."""
    done = 0
    for _ in range(rounds):
        p = subprocess.run([bmb, "check"] + ttv.sources(work), cwd=work, capture_output=True, text=True)
        fixes = {}
        for line in p.stdout.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("code") == "E0434" and d.get("fix", {}).get("replacement") and d["line"] == d["end_line"]:
                fixes.setdefault(d["file"], []).append((d["line"], d["col"], d["end_col"], d["fix"]["replacement"]))
        if not fixes:
            break
        for f, fs in fixes.items():
            path = os.path.join(work, f)
            lines = open(path, encoding="utf-8").read().split("\n")
            seen = set()
            for ln, c0, c1, rep in sorted(fs, reverse=True):
                if ln in seen:
                    continue
                seen.add(ln)
                b = lines[ln - 1].encode("utf-8")
                lines[ln - 1] = (b[:c0 - 1] + rep.encode("utf-8") + b[c1 - 1:]).decode("utf-8")
                done += 1
            open(path, "w", encoding="utf-8").write("\n".join(lines))
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bmb", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-kind", type=int, default=10)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--floor", type=int, default=3)
    a = ap.parse_args()
    src, keep = os.path.join(a.work, "src"), os.path.join(a.work, "src-keep")
    shutil.rmtree(keep, ignore_errors=True)
    shutil.copytree(src, keep)
    out = open(a.out, "w", encoding="utf-8")

    def emit(r):
        r["load"] = os.getloadavg()[0]
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
        out.flush()
        print(json.dumps({k: v for k, v in r.items() if k != "stats"}, ensure_ascii=False), flush=True)

    def restore():
        shutil.rmtree(src)
        shutil.copytree(keep, src)

    emit({"kind": "start", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "bmb": a.bmb})
    for k in range(a.floor):
        emit({"kind": "floor", "rep": k, **ttv.once(a.bmb, a.work)})
    cs = ttv.candidates(src)["type"]
    step = max(1, len(cs) // a.per_kind)
    for slot in range(a.per_kind):
        i, taken = slot * step, False
        while i < min(len(cs), (slot + 1) * step) and not taken:
            ttv.Edit(cs[i]).apply()
            fixed = reorder(a.bmb, a.work)
            changed = sum(open(os.path.join(src, f)).read() != open(os.path.join(keep, f)).read() for f in os.listdir(keep))
            if ttv.checks(a.bmb, a.work):
                taken = True
                for rep in range(a.reps):
                    emit({"kind": "type+fix", "candidates": len(cs), "index": i, "file": os.path.basename(cs[i][0]),
                          "name": cs[i][2], "files_changed": changed, "literals_reordered": fixed, "rep": rep, **ttv.once(a.bmb, a.work)})
            else:
                emit({"kind": "type+fix", "skipped": os.path.basename(cs[i][0]) + ":" + cs[i][2]})
            restore()
            i += 1
    emit({"kind": "end", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


if __name__ == "__main__":
    main()
