#!/usr/bin/env python3
"""The search within bounds, put to the mutants that were caught only as undecided.

  bounded.py run --bmb BMB --prior ROWS.jsonl --out OUT.jsonl [--all] [--limit-kb KB] -- FILE..
      ROWS.jsonl holds the rows of the earlier measurement (mutants3.py). Of them, the mutants "caught only as undecided"
      (refuted == 0 and undecided_obligations > 0; with --all, every mutant caught) are made again by the same (def, site):
      the row of `BMB mutate --def DEF FILE..` with that site is found, and its before and after must equal the earlier row's.
      The text of the mutated unit is put in place of the file that declares the unit, in a copy, and two runs are made:
        plain  : BMB verify --def DEF FILE..
        search : BMB verify --bounded-search --def DEF FILE..
      Each row counts the errors of the two runs: decided failures (errors other than E0811), undecided (E0811), counterexamples
      the search gave ("found by the search within"), and the mark that no counterexample is within the bounds (E0811 with "bounded").
  bounded.py table OUT.jsonl..

Class (per mutant, by the search run):
  cex     the search gave at least one counterexample
  bounded no counterexample, and every undecided obligation left carries "no counterexample within these bounds"
  silent  no counterexample, and an undecided obligation without the mark is left
  other   the plain run differs from the earlier row (not a mutant caught only as undecided): the row says why
Standard library only.
"""
import argparse, json, os, re, resource, shutil, subprocess, sys, tempfile, time


def run(cmd, limit_kb):
    def lim():
        if limit_kb:
            resource.setrlimit(resource.RLIMIT_AS, (limit_kb * 1024, limit_kb * 1024))
    t = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, preexec_fn=lim)
    return p, round(time.time() - t, 1)


def count(out, d):
    """Counts of errors: decided failures, undecided, counterexamples of the search, undecided with the bounds mark. And the status of d."""
    c = {"decided": 0, "undecided": 0, "search_cex": 0, "bounded_mark": 0, "status": None, "codes": []}
    for line in out.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("def") == d and "status" in r:
            c["status"] = r["status"]
        if r.get("severity") != "error":
            continue
        c["codes"].append(r.get("code"))
        if r.get("code") == "E0811":
            c["undecided"] += 1
            if "bounded" in r:
                c["bounded_mark"] += 1
        else:
            c["decided"] += 1
            if "found by the search within" in r.get("message", ""):
                c["search_cex"] += 1
    c["codes"] = sorted(c["codes"])
    return c


def unit_file(files, unit):
    """The file that declares unit `unit` (the one with `mod unit {` starting a line at column 0)."""
    hits = [f for f in files if re.search(r"(?m)^mod %s \{" % re.escape(unit), open(f).read())]
    if len(hits) != 1:
        raise SystemExit(f"unit {unit}: {len(hits)} files declare it")
    return hits[0]


def cmd_run(a):
    prior = [json.loads(l) for l in open(a.prior)]
    picked = [r for r in prior if r.get("row") == "mutant" and r.get("where") in ("same", "other")
              and (a.all or (r.get("refuted") == 0 and r.get("undecided_obligations", 0) > 0))]
    files = a.files
    out = open(a.out, "w")
    def emit(r):
        out.write(json.dumps(r, ensure_ascii=False) + "\n"); out.flush()
    ver, _ = run([a.bmb, "check", "--version"], 0)
    emit({"row": "setup", "bmb": a.bmb, "prior": a.prior, "picked": len(picked), "of": sum(1 for r in prior if r.get("row") == "mutant"), "files": len(files), "all": a.all})
    cache = {}
    for r in picked:
        d = r["def"]
        if d not in cache:
            p, _ = run([a.bmb, "mutate", "--def", d, *files], a.limit_kb)
            rows = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
            cache[d] = {m["site"]: m for m in rows if "def" in m} if p.returncode == 0 else None
        ms = cache[d]
        base = {"row": "mutant", "def": d, "site": r["site"], "before": r["before"], "after": r["after"]}
        if ms is None or r["site"] not in ms:
            emit({**base, "class": "other", "why": "no such mutant"}); continue
        m = ms[r["site"]]
        if (m["before"], m["after"]) != (r["before"], r["after"]):
            emit({**base, "class": "other", "why": "the mutant differs", "now": [m["before"], m["after"]]}); continue
        tmp = tempfile.mkdtemp(prefix="bounded-")
        try:
            target = unit_file(files, m["unit"])
            new = []
            for f in files:
                g = os.path.join(tmp, os.path.basename(f))
                if f == target:
                    open(g, "w").write(m["text"])
                else:
                    shutil.copy(f, g)
                new.append(g)
            chk, _ = run([a.bmb, "check", *new], a.limit_kb)
            if chk.returncode != 0:
                emit({**base, "class": "other", "why": "the mutant's text does not check", "check": chk.stdout[:300]}); continue
            p1, s1 = run([a.bmb, "verify", "--def", d, *new], a.limit_kb)
            p2, s2 = run([a.bmb, "verify", "--bounded-search", "--def", d, *new], a.limit_kb)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        c1, c2 = count(p1.stdout, d), count(p2.stdout, d)
        row = {**base, "plain": c1, "search": c2, "plain_seconds": s1, "search_seconds": s2, "exit": [p1.returncode, p2.returncode]}
        if not a.all and not (c1["decided"] == 0 and c1["undecided"] > 0):
            row.update({"class": "other", "why": "plain is not undecided-only"})
        elif c2["search_cex"] > 0:
            row["class"] = "cex"
        elif c2["undecided"] > 0 and c2["bounded_mark"] == c2["undecided"]:
            row["class"] = "bounded"
        elif c2["undecided"] > 0:
            row["class"] = "silent"
        else:
            row.update({"class": "other", "why": "nothing left undecided and no counterexample"})
        emit(row)
    emit({"row": "end"})
    print("END")


def cmd_table(a):
    print("| Material | Mutants of the earlier measurement | Picked | Counterexample given (cex) | None within the bounds (bounded) | No mark (silent) | Other | plain seconds (median) | search seconds (median) |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for f in a.rows:
        rows = [json.loads(l) for l in open(f)]
        st = rows[0]; ms = [r for r in rows if r.get("row") == "mutant"]
        n = lambda k: sum(1 for r in ms if r.get("class") == k)
        med = lambda k: (sorted(r[k] for r in ms if k in r) or [0])[len([r for r in ms if k in r]) // 2]
        done = "" if rows[-1].get("row") == "end" else " (did not finish)"
        print(f"| `{os.path.basename(f)}`{done} | {st['of']} | {st['picked']} | {n('cex')} | {n('bounded')} | {n('silent')} | {n('other')} | {med('plain_seconds')} | {med('search_seconds')} |")
    for f in a.rows:
        for r in (json.loads(l) for l in open(f)):
            if r.get("class") == "other":
                print(f"- other: `{r['def']}` site {r['site']}: {r.get('why')}")


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
r = sub.add_parser("run"); r.add_argument("--bmb", required=True); r.add_argument("--prior", required=True); r.add_argument("--out", required=True)
r.add_argument("--all", action="store_true"); r.add_argument("--limit-kb", type=int, default=9000000); r.add_argument("files", nargs="+")
t = sub.add_parser("table"); t.add_argument("rows", nargs="+")
a = ap.parse_args()
{"run": cmd_run, "table": cmd_table}[a.cmd](a)
