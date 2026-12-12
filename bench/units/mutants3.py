#!/usr/bin/env python3
"""Body mutants counted three ways: caught in the changed definition, caught only in others, not caught.

The mutants are those `bmb mutate` makes and no others (the sites of W0904, no limit). For each, the whole program is
proved with `bmb verify`, and the definitions whose status differs from the base (no mutant) are written down.

  mutants3.py port --bmb BMB --cache DIR --def PATH.. --out rows.jsonl -- selfhost/*.bmb
      A program whose every file is one unit (the port). DIR is a warm cache built with BMB (each mutant runs in a copy of it).
  mutants3.py package --bmb BMB --gotgan GOTGAN --dir PKG --out rows.jsonl [--def PATH..]
      A gotgan package. Without --def, every executable function of the package's units (the fn of `bmb query units`
      that `bmb mutate` takes). For each mutant, the proof (`bmb verify`, with the files of the packages it depends on)
      and the tests (`gotgan test`) run in a copy of the package. `bmb build` does not build a mutant whose proof fails,
      so its tests run in a driver built with `emit-llvm --all-checks` and clang (the row's test_built_by says which).
  mutants3.py table rows.jsonl..

Row: {"row":"mutant","def","site","before","after","check_error","failed":[definitions..],"where":"same|other|none",
     "undecided":bool, "tests":{"passed","failed","built"}|null, "test_built_by"}
  where: same = the changed definition fails (also when others fail with it; failed lists them),
         other = the changed definition stands and only others fail, none = every definition is as in the base.
"""
import argparse, glob, json, os, shutil, stat, subprocess, sys, tempfile, time


def run(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)


def statuses(out):
    """The status of each definition, the codes of the errors, [decided failures, undecided] (an error row with "could not decide" is undecided)."""
    st, errs, und = {}, [], [0, 0]
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if "def" in d and "status" in d:
            st[d["def"]] = d["status"]
        elif d.get("severity") == "error":
            errs.append(d.get("code"))
            und[1 if "could not decide" in d.get("message", "") else 0] += 1
    return st, errs, und


def mutants(bmb, defs, files):
    args = [bmb, "mutate"]
    for d in defs:
        args += ["--def", d]
    p = run(args + files)
    rows = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
    if p.returncode != 0 or not rows or not rows[-1].get("summary"):
        sys.exit(f"mutate failed ({p.returncode}): {p.stdout[-300:]} {p.stderr[-300:]}")
    return rows[:-1]


def folded_base(ms, unit):
    """The text `bmb mutate` would have printed of the unit without a mutant: line by line, the most frequent line among the `text` of its mutants.
    One mutant changes a few lines, so with three or more mutants the majority of each line is the unmutated line."""
    texts = [m["text"].split("\n") for m in ms if m["unit"] == unit]
    if len(texts) < 3 or len({len(t) for t in texts}) != 1:
        return None
    out = []
    for i in range(len(texts[0])):
        count = {}
        for t in texts:
            count[t[i]] = count.get(t[i], 0) + 1
        out.append(max(count, key=count.get))
    return out


def applied(source, m, base):
    """The source with one mutant put in. The `text` of `bmb mutate` was not used whole when this was written: it had constants unfolded to
    their values, which does not pass the type check in a unit with an array constant (found on hex in a trial run). Instead, only the lines where `text`
    differs from the unmutated form (folded_base) are carried to the same lines of the source. Where that line differs between the source and the unfolded
    form (the mutated line is one a constant was unfolded in) it cannot be carried (None)."""
    src = source.rstrip("\n").split("\n")
    text = m["text"].rstrip("\n").split("\n")
    if base is None:
        return None
    base = base[:len(text)]
    if not (len(src) == len(text) == len(base)):
        return None
    changed = [i for i in range(len(text)) if text[i] != base[i]]
    if not changed:
        return None
    if any(src[i] != base[i] for i in changed):
        # A line a constant was unfolded in: if `before` occurs once in that line of the source, that is replaced.
        i = m["line"] - 1
        if changed == [i] and m["before"] and src[i].count(m["before"]) == 1:
            src[i] = src[i].replace(m["before"], m["after"])
            return "\n".join(src) + "\n"
        return None
    for i in changed:
        src[i] = text[i]
    return "\n".join(src) + "\n"


def classify(base, st, errs, target):
    if not st:
        return {"check_error": sorted(set(errs)), "failed": [], "where": "check"}
    failed = sorted(d for d in base if st.get(d) != base[d])
    where = "same" if target in failed else ("other" if failed else "none")
    return {"check_error": [], "failed": failed, "where": where}


def emitter(path):
    out = open(path, "w", encoding="utf-8")

    def emit(r):
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
        out.flush()
        print(json.dumps({k: v for k, v in r.items() if k != "text"}, ensure_ascii=False)[:400], flush=True)
    return emit


def cmd_port(a):
    emit = emitter(a.out)
    files = [os.path.abspath(f) for f in a.files]
    by_unit = {os.path.splitext(os.path.basename(f))[0]: f for f in files}
    work = tempfile.mkdtemp(prefix="m3-")
    src = os.path.join(work, "src")
    os.mkdir(src)
    for f in files:
        shutil.copy(f, src)
    local = sorted(glob.glob(os.path.join(src, "*.bmb")))
    c = os.path.join(work, "cache")

    def verify():
        shutil.rmtree(c, ignore_errors=True)
        shutil.copytree(a.cache, c)
        t = time.monotonic()
        p = run([a.bmb, "verify", "--cache", c] + local)
        return statuses(p.stdout), round(time.monotonic() - t, 1), p.returncode

    (base, errs, _), secs, code = verify()
    emit({"row": "base", "material": "port", "defs": len(base), "not_verified": sorted(d for d in base if base[d] != "verified"),
          "errors": errs, "exit": code, "seconds": secs})
    ms = mutants(a.bmb, a.defs, files)
    bases = {u: folded_base(ms, u) for u in {m["unit"] for m in ms}}
    for m in ms:
        f = os.path.join(src, os.path.basename(by_unit[m["unit"]]))
        keep = open(f, encoding="utf-8").read()
        text = applied(keep, m, bases.get(m["unit"]))
        if text is None:
            emit({"row": "mutant", "material": "port", "def": m["def"], "site": m["site"], "line": m["line"], "before": m["before"],
                  "after": m["after"], "check_error": [], "failed": [], "where": "not applied", "undecided": False, "tests": None})
            continue
        open(f, "w", encoding="utf-8").write(text)
        (st, errs, und), secs, code = verify()
        open(f, "w", encoding="utf-8").write(keep)
        emit({"row": "mutant", "material": "port", "def": m["def"], "site": m["site"], "line": m["line"], "before": m["before"],
              "after": m["after"], **classify(base, st, errs, m["def"]), "undecided": und[1] > 0, "refuted": und[0], "undecided_obligations": und[1], "tests": None, "seconds": secs})
    emit({"row": "end", "mutants": len(ms)})
    shutil.rmtree(work, ignore_errors=True)


SHIM = """#!/bin/sh
# `bmb build FILES.. -o OUT` without the proof: the IR with every runtime check kept, then clang.
if [ "$1" = build ]; then
    shift
    out=; files=
    while [ $# -gt 0 ]; do
        if [ "$1" = -o ]; then out=$2; shift 2; else files="$files $1"; shift; fi
    done
    "{bmb}" emit-llvm --all-checks $files -o "$out.ll" || exit 1
    exec clang -O2 -Wno-override-module -o "$out" "$out.ll"
fi
exec "{bmb}" "$@"
"""


def closure(pkg):
    """The directories of the package and of the packages it depends on by path (following deps.packages of the manifests)."""
    seen, todo = [], [os.path.abspath(pkg)]
    while todo:
        d = todo.pop()
        if d in seen:
            continue
        seen.append(d)
        decl = json.load(open(os.path.join(d, "package.json")))
        for dep in decl.get("deps", {}).get("packages", {}).values():
            todo.append(os.path.abspath(os.path.join(d, dep["path"])))
    return seen


def cmd_package(a):
    emit = emitter(a.out)
    work = tempfile.mkdtemp(prefix="m3-")
    dirs = closure(a.dir)
    # The copies are sibling directories: the manifest's dependency paths (`../hex`) hold as they are.
    parents = {os.path.dirname(d) for d in dirs}
    if len(parents) != 1:
        sys.exit("the closure is not a set of sibling directories")
    for d in dirs:
        shutil.copytree(d, os.path.join(work, os.path.basename(d)), ignore=shutil.ignore_patterns("target"))
    pkg = os.path.join(work, os.path.basename(os.path.abspath(a.dir)))
    decl = json.load(open(os.path.join(pkg, "package.json")))
    own = [os.path.join(pkg, "src", u + ".bmb") for u in decl["units"]]
    files = own + [f for d in dirs[1:] for f in sorted(glob.glob(os.path.join(work, os.path.basename(d), "src", "*.bmb")))]
    shim = os.path.join(work, "bmb-unproved")
    open(shim, "w").write(SHIM.replace("{bmb}", os.path.abspath(a.bmb)))
    os.chmod(shim, os.stat(shim).st_mode | stat.S_IXUSR)

    def verify():
        t = time.monotonic()
        p = run([a.bmb, "verify"] + files)
        return statuses(p.stdout), round(time.monotonic() - t, 1), p.returncode

    def tests(bmb):
        shutil.rmtree(os.path.join(pkg, "target"), ignore_errors=True)
        # The test driver gets an address space limit (4GB): a mutant that allocates without end must not use up the machine.
        p = subprocess.run(["bash", "-c", 'ulimit -v 4000000; exec "$@"', "sh", a.gotgan, "--package", pkg, "test"],
                           env=dict(os.environ, BMB=bmb), capture_output=True, text=True)
        res = {"passed": 0, "failed": 0, "built": True, "exit": p.returncode}
        suites = 0
        for line in p.stdout.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("command") == "test" and "passed" in d:
                suites += 1
                res["passed"] += d["passed"]
                res["failed"] += d["failed"]
                res["built"] = res["built"] and bool(d.get("built", True))
        if suites == 0:
            res["built"] = False
            res["stderr"] = p.stderr[-300:]
        return res

    (base, errs, _), secs, code = verify()
    bt = tests(os.path.abspath(a.bmb))
    bs = tests(shim)
    emit({"row": "base", "material": decl["name"], "defs": len(base), "not_verified": sorted(d for d in base if base[d] != "verified"),
          "errors": errs, "exit": code, "seconds": secs, "tests": bt, "tests_unproved_build": bs})
    defs = a.defs
    if not defs:
        p = run([a.bmb, "query", "units", "--"] + files)
        for line in p.stdout.splitlines():
            d = json.loads(line)
            if d.get("kind") == "def" and d.get("def_kind") == "fn" and "library" not in d and d["path"].split("::")[0] in decl["units"]:
                if run([a.bmb, "mutate", "--def", d["path"]] + files).returncode == 0:
                    defs.append(d["path"])
    ms = mutants(a.bmb, defs, files)
    bases = {u: folded_base(ms, u) for u in {m["unit"] for m in ms}}
    emit({"row": "defs", "defs": defs, "mutants": len(ms)})
    for m in ms:
        f = os.path.join(pkg, "src", m["unit"] + ".bmb")
        keep = open(f, encoding="utf-8").read()
        text = applied(keep, m, bases.get(m["unit"]))
        if text is None:
            emit({"row": "mutant", "material": decl["name"], "def": m["def"], "site": m["site"], "line": m["line"], "before": m["before"],
                  "after": m["after"], "check_error": [], "failed": [], "where": "not applied", "undecided": False, "tests": None})
            continue
        open(f, "w", encoding="utf-8").write(text)
        (st, errs, und), secs, code = verify()
        cl = classify(base, st, errs, m["def"])
        by = "bmb build" if cl["where"] == "none" else "emit-llvm --all-checks"
        t = tests(os.path.abspath(a.bmb) if cl["where"] == "none" else shim) if cl["where"] != "check" else None
        open(f, "w", encoding="utf-8").write(keep)
        emit({"row": "mutant", "material": decl["name"], "def": m["def"], "site": m["site"], "line": m["line"], "before": m["before"],
              "after": m["after"], **cl, "undecided": und[1] > 0, "refuted": und[0], "undecided_obligations": und[1], "tests": t, "test_built_by": by, "seconds": secs})
    emit({"row": "end", "mutants": len(ms)})
    shutil.rmtree(work, ignore_errors=True)


def cmd_table(a):
    print("| Material | Mutants | Fail in the same definition | Fail only in others | Not caught | Not caught, killed by tests | Caught by nothing | Caught by the contract, also killed by tests | Caught as undecided only |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for path in a.rows:
        rows = [json.loads(l) for l in open(path, encoding="utf-8")]
        ms = [r for r in rows if r["row"] == "mutant"]
        if not ms:
            continue
        n = len(ms)
        w = lambda k: [r for r in ms if r["where"] == k]
        killed = lambda r: r["tests"] is not None and (r["tests"]["failed"] > 0 or not r["tests"]["built"])
        has_tests = any(r["tests"] is not None for r in ms)
        none = w("none")
        caught = w("same") + w("other")
        tk = sum(1 for r in none if killed(r))
        pct = lambda x: f"{x} ({x / n:.0%})"
        print(f"| {ms[0]['material']} | {n} | {pct(len(w('same')))} | {pct(len(w('other')))} | {pct(len(none))} | "
              + (f"{pct(tk)} | {pct(len(none) - tk)} | {sum(1 for r in caught if killed(r))} / {len(caught)}" if has_tests else "no tests | — | —")
              + f" | {sum(1 for r in caught if r['undecided'] and not r.get('refuted', 1))} |" + (f" mutants stopped by the type check {len(w('check'))}" if w("check") else "") + (f" mutants that could not be put in {len(w('not applied'))}" if w("not applied") else ""))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("port")
    p.add_argument("--bmb", required=True); p.add_argument("--cache", required=True); p.add_argument("--out", required=True)
    p.add_argument("--def", dest="defs", action="append", required=True)
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_port)
    k = sub.add_parser("package")
    k.add_argument("--bmb", required=True); k.add_argument("--gotgan", required=True); k.add_argument("--dir", required=True)
    k.add_argument("--out", required=True); k.add_argument("--def", dest="defs", action="append", default=[])
    k.set_defaults(fn=cmd_package)
    t = sub.add_parser("table")
    t.add_argument("rows", nargs="+")
    t.set_defaults(fn=cmd_table)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
