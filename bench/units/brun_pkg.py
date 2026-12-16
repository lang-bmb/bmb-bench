#!/usr/bin/env python3
"""The compiler's own bounded run (`bmb verify --bounded-run`, an experimental
branch of lang-bmb) over every mutant of a package: of the mutants caught only
as undecided, for how many a run reports an input.

  brun_pkg.py run --bmb BMB --dir PKG --out OUT.jsonl [--only ROWS.jsonl]
      PKG: a package directory (package.json, src/). The package and the
      packages it depends on by path are copied; every executable function of
      its units that `BMB mutate` takes is mutated (no limit), as
      mutants3.py does it. For each mutant the whole program is proved once
      with `BMB verify --bounded-run` (address space limited to 9 GB), from
      the copy's directory and under relative file names, so that the output
      does not depend on where the copy is. The row keeps how the mutant is
      caught (mutants3.py's `where`, `refuted`, `undecided_obligations`),
      what the output says of a run, and the sha256 of the output.
      --only: run only the mutants ROWS.jsonl has as caught only as undecided
      (a second run, to compare outputs).
  brun_pkg.py table OUT.jsonl..
  brun_pkg.py same A.jsonl B.jsonl
      whether every mutant of B has the same output in A, byte for byte.

Row of a mutant: {"row":"mutant","material","def","site","line","before","after",
  "where":"same|other|none|check|not applied","failed":[..],"refuted":N,"undecided_obligations":N,
  "undecided_only":bool, "sha","exit","seconds",
  "own":[{"input","check","line","col"}]       a run attached to an E0811 diagnostic (`run`)
  "other":[..], "internal":[..]                the `run_other` and `run_internal` of the definitions' rows
  "runs":{DEF:{"skipped"|"run"|"fuel_inputs"|"run_error":..}}   what each definition's row says of its run
  "class": for a mutant caught only as undecided: "reported" (own or other is not empty),
           "skipped" (no definition was run), "silent" (some definition was run and nothing stopped);
           for the others the value of `where`}
Standard library only.
"""
import argparse, glob, hashlib, json, os, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mutants3 as m3  # noqa: E402
import run as earlier  # noqa: E402


def reports(out):
    """What the output of `verify --bounded-run` says of runs, over all definitions."""
    rep = {"own": [], "other": [], "internal": [], "runs": {}}
    for line in out.splitlines():
        if not line.startswith("{"):
            continue
        r = json.loads(line)
        if r.get("code") == "E0811" and "run" in r:
            rep["own"].append({"input": r["run"]["input"], "check": r["run"]["check"], "line": r["line"], "col": r["col"]})
        if "def" in r and "status" in r:
            keep = {k: r[k] for k in ("skipped", "run", "fuel_inputs", "run_error") if k in r}
            if keep:
                rep["runs"][r["def"]] = keep
            rep["other"].extend(r.get("run_other", []))
            rep["internal"].extend(r.get("run_internal", []))
    return rep


def cmd_run(a):
    only = None
    if a.only:
        only = {(r["def"], r["site"]) for r in map(json.loads, open(a.only)) if r.get("row") == "mutant" and r.get("undecided_only")}
    out = open(a.out, "w", encoding="utf-8")

    def emit(r):
        out.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        out.flush()

    bmb = os.path.abspath(a.bmb)
    work = tempfile.mkdtemp(prefix="brunpkg-")
    dirs = m3.closure(a.dir)
    if len({os.path.dirname(d) for d in dirs}) != 1:
        sys.exit("the closure is not a set of sibling directories")
    for d in dirs:
        shutil.copytree(d, os.path.join(work, os.path.basename(d)), ignore=shutil.ignore_patterns("target"))
    name = os.path.basename(os.path.abspath(a.dir))
    decl = json.load(open(os.path.join(work, name, "package.json")))
    own = [os.path.join(name, "src", u + ".bmb") for u in decl["units"]]
    files = own + [os.path.relpath(f, work) for d in dirs[1:] for f in sorted(glob.glob(os.path.join(work, os.path.basename(d), "src", "*.bmb")))]

    def verify():
        t = time.monotonic()
        p = earlier.sh([bmb, "verify", "--bounded-run", *files], cwd=work)
        return p, round(time.monotonic() - t, 1)

    p, secs = verify()
    base, errs, _ = m3.statuses(p.stdout.decode(errors="replace"))
    emit({"row": "base", "material": decl["name"], "defs": len(base), "not_verified": sorted(d for d in base if base[d] != "verified"),
          "errors": errs, "exit": p.returncode, "seconds": secs, "files": files, "only": bool(a.only)})
    full = [os.path.join(work, f) for f in files]
    defs = []
    q = m3.run([bmb, "query", "units", "--"] + full)
    for line in q.stdout.splitlines():
        d = json.loads(line)
        if d.get("kind") == "def" and d.get("def_kind") == "fn" and "library" not in d and d["path"].split("::")[0] in decl["units"]:
            if m3.run([bmb, "mutate", "--def", d["path"]] + full).returncode == 0:
                defs.append(d["path"])
    ms = m3.mutants(bmb, defs, full)
    bases = {u: m3.folded_base(ms, u) for u in {m["unit"] for m in ms}}
    emit({"row": "defs", "defs": defs, "mutants": len(ms)})
    for m in ms:
        row = {"row": "mutant", "material": decl["name"], "def": m["def"], "site": m["site"], "line": m["line"], "before": m["before"], "after": m["after"]}
        if only is not None and (m["def"], m["site"]) not in only:
            continue
        f = os.path.join(work, name, "src", m["unit"] + ".bmb")
        keep = open(f, encoding="utf-8").read()
        text = m3.applied(keep, m, bases.get(m["unit"]))
        if text is None:
            emit({**row, "where": "not applied", "failed": [], "undecided_only": False, "class": "not applied"})
            continue
        open(f, "w", encoding="utf-8").write(text)
        p, secs = verify()
        open(f, "w", encoding="utf-8").write(keep)
        o = p.stdout.decode(errors="replace")
        st, errs, und = m3.statuses(o)
        cl = m3.classify(base, st, errs, m["def"])
        rep = reports(o)
        caught = cl["where"] in ("same", "other")
        uo = caught and und[0] == 0 and und[1] > 0
        if not uo:
            c = cl["where"]
        elif rep["own"] or rep["other"]:
            c = "reported"
        elif any("run" in v for v in rep["runs"].values()):
            c = "silent"
        else:
            c = "skipped"
        emit({**row, **cl, "refuted": und[0], "undecided_obligations": und[1], "undecided_only": uo,
              "sha": hashlib.sha256(p.stdout).hexdigest(), "exit": p.returncode, "seconds": secs, **rep, "class": c})
    emit({"row": "end", "mutants": len(ms)})
    shutil.rmtree(work, ignore_errors=True)
    print("END")


def cmd_table(a):
    total = {"mutants": 0, "D (caught only as undecided)": 0, "reported": 0}
    per = {}
    for path in a.rows:
        rows = [json.loads(l) for l in open(path, encoding="utf-8")]
        ms = [r for r in rows if r.get("row") == "mutant"]
        if not ms:
            continue
        for r in ms:
            for k in ("own", "other", "internal"):
                r.setdefault(k, [])
            r.setdefault("runs", {})
        uo = [r for r in ms if r["undecided_only"]]
        rep = [r for r in uo if r["class"] == "reported"]
        why = {}
        for r in uo:
            if r["class"] == "skipped":
                k = "+".join(sorted({v.get("skipped", "?") for v in r["runs"].values()})) or "no run row"
                why[k] = why.get(k, 0) + 1
        checks = {}
        for r in rep:
            for k in ("own", "other"):
                for x in r[k]:
                    checks[x["check"]] = checks.get(x["check"], 0) + 1
        by = {}
        for r in uo:
            e = by.setdefault(r["def"], {"D": 0, "reported": 0, "skipped": 0, "silent": 0})
            e["D"] += 1
            e[r["class"]] += 1
        per[ms[0]["material"]] = {
            "mutants": len(ms), "where": {w: sum(r["where"] == w for r in ms) for w in sorted({r["where"] for r in ms})},
            "D (caught only as undecided)": len(uo), "reported": len(rep),
            "reported with own": sum(bool(r["own"]) for r in rep), "reported with other only": sum(not r["own"] for r in rep),
            "with internal": sum(bool(r["internal"]) for r in ms), "skipped by reason": why, "silent": sum(r["class"] == "silent" for r in uo),
            "checks of the reports": checks, "mutants with inputs out of steps": sum(any("fuel_inputs" in v for v in r["runs"].values()) for r in ms),
            "inputs out of steps": sum(v.get("fuel_inputs", 0) for r in ms for v in r["runs"].values()),
            "run errors": sum(any("run_error" in v for v in r["runs"].values()) for r in ms),
            "seconds": round(sum(r.get("seconds", 0) for r in ms), 1), "by definition": by,
        }
        total["mutants"] += len(ms)
        total["D (caught only as undecided)"] += len(uo)
        total["reported"] += len(rep)
    d = total["D (caught only as undecided)"]
    total["R1' reported of D"] = round(total["reported"] / d, 4) if d else None
    print(json.dumps({"total": total, "by material": per}, indent=1, ensure_ascii=False))


def cmd_same(a):
    def shas(f):
        return {(r["material"], r["def"], r["site"]): r.get("sha") for r in map(json.loads, open(f)) if r.get("row") == "mutant" and "sha" in r}
    x, y = shas(a.a), shas(a.b)
    diff = sorted(k for k in y if x.get(k) != y[k])
    print(json.dumps({"compared": len(y), "different": len(diff), "which": diff[:20]}))
    return 1 if diff else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--bmb", required=True); r.add_argument("--dir", required=True); r.add_argument("--out", required=True); r.add_argument("--only")
    t = sub.add_parser("table"); t.add_argument("rows", nargs="+")
    s = sub.add_parser("same"); s.add_argument("a"); s.add_argument("b")
    a = ap.parse_args()
    return {"run": cmd_run, "table": cmd_table, "same": cmd_same}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
