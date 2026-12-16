#!/usr/bin/env python3
"""The compiler's own bounded run (`bmb verify --bounded-run`, an experimental
branch of lang-bmb) over the mutants the earlier measure ran by hand (run.py).

  brun.py run --bmb BMB --material port|pe --prior ROWS.jsonl --out OUT.jsonl -- FILE..
      ROWS.jsonl: the rows of bounded.py, as run.py takes them; the mutants of
      class silent are made again by (def, site) and must have the earlier
      row's before and after. For each: the mutated program is written to a
      directory, `BMB verify --bounded-run --def DEF` runs there once, and
      what it reports of a run is kept (`own`: on the undecided obligation;
      `other`, `internal`: in the definition's row). Then each reported input
      is run alone through run.py's build of the same mutant and its driver:
      `again` says whether that run stops too (exit code not 0). An input
      run.py's driver cannot take is `cannot`.
  brun.py table --earlier RUN.jsonl.. --rows OUT.jsonl..
      RUN.jsonl: run.py's rows of the same mutants (which of them stopped).
  brun.py same A.jsonl B.jsonl
      whether two runs gave the same output for every mutant, byte for byte.
Standard library only.
"""
import argparse, hashlib, json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run as earlier  # noqa: E402


def driver_input(d, shown):
    """(arguments of run.py's driver, the input's bytes) for an input the
    compiler reports of definition d, or None."""
    name = d.rsplit("::", 1)[1]
    try:
        if name == "escape_with":
            return ["e1" if shown["spaces"] else "e0"], shown["s"].encode()
        if name == "unescape":
            return ["u"], shown["s"].encode()
        if name == "percent_decode":
            return ["d"], bytes(shown["input"])
    except (KeyError, TypeError, ValueError):
        pass
    return None


def reports(out, d):
    """What the output of `verify --bounded-run --def d` says of a run."""
    rep = {"own": [], "other": [], "internal": []}
    for line in out.splitlines():
        if not line.startswith("{"):
            continue
        r = json.loads(line)
        if r.get("code") == "E0811" and "run" in r:
            rep["own"].append({"input": r["run"]["input"], "check": r["run"]["check"], "line": r["line"], "col": r["col"]})
        if r.get("def") == d:
            for k in ("skipped", "run", "fuel_inputs", "run_error", "status"):
                if k in r:
                    rep[k] = r[k]
            for x in r.get("run_other", []):
                rep["other"].append(x)
            for x in r.get("run_internal", []):
                rep["internal"].append(x)
    return rep


def cmd_run(a):
    prior = [json.loads(l) for l in open(a.prior)]
    picked = [r for r in prior if r.get("row") == "mutant" and r.get("class") == "silent"]
    drv = os.path.join(HERE, "drv_port.bmb" if a.material == "port" else "drv_pe.bmb")
    unit = "incremental" if a.material == "port" else "percent_encoding"
    target = earlier.unit_file(a.files, unit)
    bmb = os.path.abspath(a.bmb)
    out = open(a.out, "w")

    def emit(r):
        out.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        out.flush()

    emit({"row": "setup", "material": a.material, "prior": a.prior, "picked": len(picked)})
    tmp = tempfile.mkdtemp(prefix="brun2-")
    cache = {}
    for n, r in enumerate(picked):
        d = r["def"]
        if d not in cache:
            p = earlier.sh([bmb, "mutate", "--def", d, *a.files])
            rows = [json.loads(l) for l in p.stdout.decode().splitlines() if l.startswith("{")]
            cache[d] = {m["site"]: m for m in rows if "text" in m} if p.returncode == 0 else None
        row = {"row": "mutant", "def": d, "site": r["site"], "before": r["before"], "after": r["after"]}
        ms = cache[d]
        if ms is None or r["site"] not in ms or (ms[r["site"]]["before"], ms[r["site"]]["after"]) != (r["before"], r["after"]):
            emit({**row, "class": "not made again"})
            continue
        m = ms[r["site"]]
        # The mutated program, under names that do not change between runs.
        dm = os.path.join(tmp, f"m{n}")
        os.makedirs(dm)
        names = []
        for i, g in enumerate(a.files):
            sub = os.path.join(dm, str(i))
            os.makedirs(sub)
            h = os.path.join(sub, os.path.basename(g))
            if g == target:
                open(h, "w").write(m["text"])
            else:
                shutil.copy(g, h)
            names.append(os.path.join(str(i), os.path.basename(g)))
        p = earlier.sh([bmb, "verify", "--bounded-run", "--def", d, *names], cwd=dm)
        text = p.stdout.decode(errors="replace")
        row["sha"] = hashlib.sha256(p.stdout).hexdigest()
        row["exit"] = p.returncode
        rep = reports(text, d)
        row.update(rep)
        # Each reported input again, through the earlier build and driver.
        shown = [(k, x) for k in ("own", "other", "internal") for x in rep[k]]
        if shown:
            db = os.path.join(dm, "again")
            os.makedirs(db)
            if a.material == "port":
                cut, _kept = earlier.sliced(m["text"], ["escape_with", "unescape"])
                f = os.path.join(db, "incremental.bmb")
                open(f, "w").write(cut)
                srcs = [f, drv]
            else:
                srcs = []
                for g in a.files:
                    h = os.path.join(db, os.path.basename(g))
                    open(h, "w").write(m["text"]) if g == target else shutil.copy(g, h)
                    srcs.append(h)
                srcs.append(drv)
            exe, err = earlier.build(bmb, srcs, db)
            for _k, x in shown:
                di = driver_input(d, x["input"])
                if exe is None:
                    x["again"] = "nobuild"
                elif di is None:
                    x["again"] = "cannot"
                else:
                    st, _outs = earlier.run_op(exe, di[0], [di[1]])
                    x["again"] = st["status"]
            if exe is None:
                row["again_error"] = err
        row["class"] = "reported" if shown else ("skipped" if "skipped" in rep else "silent")
        emit(row)
        shutil.rmtree(dm, ignore_errors=True)
    emit({"row": "end"})
    shutil.rmtree(tmp, ignore_errors=True)
    print("END")


def cmd_table(a):
    stopped = set()
    for f in a.earlier:
        for l in open(f):
            r = json.loads(l)
            if r.get("row") == "mutant" and r.get("class") == "trap":
                stopped.add((r["def"], r["site"]))
    rows = [json.loads(l) for f in a.rows for l in open(f)]
    ms = [r for r in rows if r.get("row") == "mutant"]
    rep = [r for r in ms if r["class"] == "reported"]
    hit = [r for r in rep if (r["def"], r["site"]) in stopped]
    inputs = [x for r in rep for k in ("own", "other", "internal") for x in r[k]]
    again = {}
    for x in inputs:
        again[x["again"]] = again.get(x["again"], 0) + 1
    by = {}
    for r in ms:
        e = by.setdefault(r["def"], {"mutants": 0, "stopped earlier": 0, "reported": 0, "reported of stopped earlier": 0, "skipped": 0})
        e["mutants"] += 1
        e["stopped earlier"] += (r["def"], r["site"]) in stopped
        e["reported"] += r["class"] == "reported"
        e["reported of stopped earlier"] += r in hit
        e["skipped"] += r["class"] == "skipped"
    print(json.dumps({
        "mutants": len(ms), "not made again": sum(r["class"] == "not made again" for r in ms),
        "stopped earlier": len(stopped), "R1 reported of stopped earlier": len(hit),
        "reported": len(rep), "reported, not stopped earlier": len(rep) - len(hit),
        "with own": sum(bool(r["own"]) for r in rep), "with other only": sum(not r["own"] and bool(r["other"]) for r in rep),
        "with internal": sum(bool(r["internal"]) for r in rep),
        "skipped": {w: sum(r.get("skipped") == w for r in ms) for w in sorted({r["skipped"] for r in ms if "skipped" in r})},
        "R2 inputs": len(inputs), "R2 again": again,
        "R5 mutants with inputs out of steps": sum("fuel_inputs" in r for r in ms), "R5 inputs out of steps": sum(r.get("fuel_inputs", 0) for r in ms),
        "run errors": sum("run_error" in r for r in ms),
        "by definition": by,
    }, indent=1, ensure_ascii=False))


def cmd_same(a):
    x, y = ({(r["def"], r["site"]): r.get("sha") for r in map(json.loads, open(f)) if r.get("row") == "mutant"} for f in (a.a, a.b))
    diff = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))
    print(json.dumps({"mutants": len(x), "different": len(diff), "which": diff[:20]}))
    return 1 if diff else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--bmb", required=True); r.add_argument("--material", required=True, choices=["port", "pe"])
    r.add_argument("--prior", required=True); r.add_argument("--out", required=True); r.add_argument("files", nargs="+")
    t = sub.add_parser("table"); t.add_argument("--earlier", nargs="+", required=True); t.add_argument("--rows", nargs="+", required=True)
    s = sub.add_parser("same"); s.add_argument("a"); s.add_argument("b")
    a = ap.parse_args()
    return {"run": cmd_run, "table": cmd_table, "same": cmd_same}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
