#!/usr/bin/env python3
"""The postcondition asked on closed inputs: for a definition, the built body is run on enumerated inputs
(`bmb dump closed`, an experimental branch of lang-bmb), and for each input that came to its end the prover is asked,
in the language's own text, whether the values the run gave break the postcondition.

For each such input, probes are added at the end of the definition's unit. A probe has the definition's parameters
(`&mut T` as `&T`, and one more parameter for the value before), a parameter for the result, a `requires` that ties
each of them to the literal of the input or of what the run printed, and one assertion:

  pre    assert(R1 && R2 ..)        the precondition; asked only when the driver could not test it by running
  post   assert(!(E1 && E2 ..))     the postcondition as written, `old(p)` read as the value before
  ctl    assert(false)              proved only if the tied values contradict each other

A probe is never called, so its `requires` is only an assumption. `bmb verify --def` proves the probes with the
encoder and the solver of the gate. An input is a violation when the precondition stands (the driver tested it, or
`pre` is verified), `post` is verified, and `ctl` is not. Nothing is read from a probe that is not verified.

  closed.py run --bmb BMB --dir PKG --rows PREV.jsonl --out OUT.jsonl
      PREV: rows of brun_pkg.py. Each mutant it has as caught only as undecided is made again (as mutants3.py puts
      mutants in) and its changed definition is asked: the inputs that came to an end, in order, 64 at a time, at most
      512 (when the precondition is not executable: the first 512 on which `pre` is verified, among the first 2,048),
      until the first violation; at most 20 minutes a mutant. --shard I/N runs the mutants whose index is I modulo N
      (N runs side by side cover them all); --until T writes the mutants not started by time T as `not run`.
  closed.py control --bmb BMB --dir PKG --out OUT.jsonl
      No mutant: every executable function of the package's units, the first 64 inputs that came to an end.
      Every definition of the package is proved, so a violation here is a defect of the method.
  closed.py again --bmb BMB --dir PKG --rows OUT.jsonl --out AGAIN.jsonl
      Every mutant of OUT once more through `dump closed` (is the output the same bytes), and the probes of each
      violation proved once more (are the statuses the same).
  closed.py table OUT.jsonl..

Row of a mutant: {"row":"mutant","material","def","site","line","before","after","class","sha","seconds",
  "dump":{..the definition's row of `dump closed`, without its head..}, "asked":N, "pre_ok":N, "probes":N,
  "ctl_verified":N, "violation":{"n","nth","input","out","status":{"pre","post","ctl"}} | null}
  class: "violated" | "no postcondition" | "skipped:WHY" | "no ended input" | "no literal of an input" (a `Vec`
         or a text among the parameters' values) | "no input with the precondition" | "none violated" | "time" |
         "not applied" | "not run" | "error"
Standard library only.
"""
import argparse, glob, hashlib, json, os, re, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mutants3 as m3  # noqa: E402
import run as earlier  # noqa: E402

BATCH, ASK, PRE_POOL, WALL = 64, 512, 2048, 20 * 60
P = "bmb_closed_"


def split_out(out):
    """What the driver printed for one input, as its literals: the result, then each `&mut` parameter's value."""
    parts = out.split(";")
    if parts[0] != "ran" or parts[-1] != "":
        return None
    return parts[1:-1]


def probes(head, row, k):
    """The text of the probes of one input, and the names of (pre, post, ctl); None when a value has no literal."""
    vals = split_out(row["out"])
    if vals is None:
        return None
    ret_name, ret_ty = head["ret"]
    muts = [n for n, ty in head["params"] if ty.startswith("&mut ")]
    if len(vals) != 1 + len(muts):
        return None
    after = dict(zip(muts, vals[1:]))
    params, before, now = [], [], []
    for (name, ty), lit in zip(head["params"], row["lits"]):
        shown = row["input"][name]
        if ty.startswith("&mut "):
            inner = ty[len("&mut "):]
            if lit is None:
                return None
            params.append(f"{name}: &{inner}")
            before.append(f"*{name} == {lit}")
            now.append((f"{P}old_{name}: &{inner}", f"*{P}old_{name} == {lit}", f"*{name} == {after[name]}"))
        elif ty.replace(" ", "") == "&[u8]":
            params.append(f"{name}: {ty}")
            before.append(f"{name}.len() == {len(shown)}")
            before.extend(f"{name}[{i}] == {b}" for i, b in enumerate(shown))
        elif lit is None:
            return None
        elif ty.startswith("&"):
            params.append(f"{name}: {ty}")
            before.append(f"*{name} == {lit}")
        else:
            params.append(f"{name}: {ty}")
            before.append(f"{name} == {lit}")
    # In `post` a `&mut` parameter is the value after, and `old(p)` the value before.
    post_params = list(params) + [p for p, _, _ in now]
    post_req = [b for b in before if not any(b.startswith(f"*{m} == ") for m in muts)] + [x for _, o, a in now for x in (o, a)]
    if ret_ty.strip() != "()":
        r = ret_name or f"{P}r"
        post_params.append(f"{r}: {ret_ty}")
        post_req.append(f"{r} == {vals[0]}")
    ens = [re.sub(r"\bold\(\s*(\w+)\s*\)", lambda m: f"{P}old_{m.group(1)}", e) for e in head["ensures"]]
    uses = f"    {head['uses']}\n" if head["uses"] else ""

    def probe(kind, ps, req, goal):
        name = f"{P}{kind}_{k}"
        req = f"\n        requires {', '.join(req)}," if req else ""
        return name, f"\n{uses}    proof fn {name}({', '.join(ps)}){req}\n    {{\n        assert({goal});\n    }}\n"

    out, names = "", {}
    if not head["filtered"]:
        names["pre"], t = probe("pre", params, before, " && ".join(f"({r})" for r in head["requires"]))
        out += t
    names["post"], t = probe("post", post_params, post_req, "!(" + " && ".join(f"({e})" for e in ens) + ")")
    out += t
    names["ctl"], t = probe("ctl", post_params, post_req, "false")
    out += t
    return out, names


class Work:
    """A copy of the package and of the packages it depends on by path; files are named relative to it."""

    def __init__(self, bmb, pkg):
        self.bmb = os.path.abspath(bmb)
        self.dir = tempfile.mkdtemp(prefix="closed-")
        dirs = m3.closure(pkg)
        if len({os.path.dirname(d) for d in dirs}) != 1:
            sys.exit("the closure is not a set of sibling directories")
        for d in dirs:
            shutil.copytree(d, os.path.join(self.dir, os.path.basename(d)), ignore=shutil.ignore_patterns("target"))
        self.name = os.path.basename(os.path.abspath(pkg))
        self.decl = json.load(open(os.path.join(self.dir, self.name, "package.json")))
        own = [os.path.join(self.name, "src", u + ".bmb") for u in self.decl["units"]]
        self.files = own + [os.path.relpath(f, self.dir) for d in dirs[1:]
                            for f in sorted(glob.glob(os.path.join(self.dir, os.path.basename(d), "src", "*.bmb")))]
        self.full = [os.path.join(self.dir, f) for f in self.files]

    def defs(self):
        out = []
        q = m3.run([self.bmb, "query", "units", "--"] + self.full)
        for line in q.stdout.splitlines():
            d = json.loads(line)
            if d.get("kind") == "def" and d.get("def_kind") == "fn" and "library" not in d and d["path"].split("::")[0] in self.decl["units"]:
                out.append(d["path"])
        return out

    def unit_file(self, unit):
        return os.path.join(self.dir, self.name, "src", unit + ".bmb")

    def dump(self, d, timeout):
        p = earlier.sh([self.bmb, "dump", "closed", "--def", d, *self.files], cwd=self.dir, timeout=timeout)
        rows = [json.loads(l) for l in p.stdout.decode(errors="replace").splitlines() if l.startswith("{")]
        head = next((r for r in rows if r.get("def") == d and "n" not in r), None)
        return head, [r for r in rows if "n" in r], hashlib.sha256(p.stdout).hexdigest(), p.returncode

    def prove(self, d, text, names, timeout):
        """The statuses of the named probes, with `text` added at the end of the unit of `d`."""
        f = self.unit_file(d.split("::")[0])
        keep = open(f, encoding="utf-8").read()
        at = keep.rstrip().rfind("}")
        open(f, "w", encoding="utf-8").write(keep[:at] + text + keep[at:])
        unit = d.rsplit("::", 1)[0]
        args = [self.bmb, "verify"]
        for n in names:
            args += ["--def", f"{unit}::{n}"]
        try:
            p = earlier.sh(args + self.files, cwd=self.dir, timeout=timeout)
            st, errs, _ = m3.statuses(p.stdout.decode(errors="replace"))
        finally:
            open(f, "w", encoding="utf-8").write(keep)
        return {n: st.get(f"{unit}::{n}") for n in names}, (sorted(set(errs)) if not st else [])


def ask(w, d, cap, deadline):
    """Runs `d` and asks its ended inputs in order. The keys of the row."""
    import subprocess
    left = lambda: max(1.0, deadline - time.monotonic())
    try:
        head, rows, sha, code = w.dump(d, left())
    except subprocess.TimeoutExpired:
        return {"class": "time", "sha": None, "dump": None, "asked": 0, "pre_ok": 0, "probes": 0, "ctl_verified": 0, "violation": None}
    res = {"sha": sha, "dump": {k: v for k, v in (head or {}).items() if k not in ("params", "ret", "requires", "ensures", "uses", "def")},
           "asked": 0, "pre_ok": 0, "probes": 0, "ctl_verified": 0, "no_literal": 0, "violation": None}
    if head is None:
        return {**res, "class": "error", "exit": code}
    if "skipped" in head:
        return {**res, "class": "skipped:" + head["skipped"]}
    if not head["ensures"]:
        return {**res, "class": "no postcondition"}
    if not rows:
        return {**res, "class": "no ended input"}
    filtered = head["filtered"]
    pool = rows[:cap] if filtered else rows[:max(cap, PRE_POOL if cap == ASK else cap)]
    for at in range(0, len(pool), BATCH):
        if time.monotonic() >= deadline:
            return {**res, "class": "time"}
        if res["pre_ok" if not filtered else "asked"] >= cap:
            break
        text, batch = "", []
        for k, row in enumerate(pool[at:at + BATCH]):
            pr = probes(head, row, at + k)
            if pr is None:
                res["no_literal"] += 1
                continue
            text += pr[0]
            batch.append((at + k, row, pr[1]))
        if not batch:
            continue
        names = [n for _, _, ns in batch for n in ns.values()]
        try:
            st, errs = w.prove(d, text, names, left())
        except subprocess.TimeoutExpired:
            return {**res, "class": "time"}
        if errs:
            return {**res, "class": "error", "check_error": errs}
        res["probes"] += len(names)
        for nth, row, ns in batch:
            s = {kind: st.get(n) for kind, n in ns.items()}
            pre = filtered or s["pre"] == "verified"
            res["asked"] += 1
            if not pre:
                continue
            if not filtered:
                if res["pre_ok"] >= cap:
                    break
                res["pre_ok"] += 1
            if s["post"] != "verified":
                continue
            if s["ctl"] == "verified":
                res["ctl_verified"] += 1
                continue
            res["violation"] = {"n": row["n"], "nth": nth, "input": row["input"], "out": row["out"], "status": s}
            return {**res, "class": "violated"}
    if res["asked"] == 0:
        return {**res, "class": "no literal of an input"}
    if not filtered and res["pre_ok"] == 0:
        return {**res, "class": "no input with the precondition"}
    return {**res, "class": "none violated"}


def mutants_of(w, only):
    defs = [d for d in w.defs() if m3.run([w.bmb, "mutate", "--def", d] + w.full).returncode == 0]
    ms = m3.mutants(w.bmb, defs, w.full)
    bases = {u: m3.folded_base(ms, u) for u in {m["unit"] for m in ms}}
    return [m for m in ms if (m["def"], m["site"]) in only], bases


def emitter(path):
    out = open(path, "w", encoding="utf-8")

    def emit(r):
        out.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        out.flush()
    return emit


def cmd_run(a, again=None):
    prev = {(r["def"], r["site"]): r for r in map(json.loads, open(a.rows)) if r.get("row") == "mutant" and (again is not None or r.get("undecided_only"))}
    emit = emitter(a.out)
    w = Work(a.bmb, a.dir)
    ms, bases = mutants_of(w, prev)
    emit({"row": "base", "material": w.decl["name"], "files": w.files, "mutants": len(ms), "wanted": len(prev), "again": again is not None,
          "shard": a.shard, "until": a.until, "started": round(time.time())})
    part, parts = (int(x) for x in a.shard.split("/"))
    for i, m in enumerate(ms):
        if i % parts != part:
            continue
        t0 = time.monotonic()
        was = prev[(m["def"], m["site"])]
        row = {"row": "mutant", "material": w.decl["name"], "def": m["def"], "site": m["site"], "line": m["line"], "before": m["before"], "after": m["after"],
               "same_text": (m["before"], m["after"]) == (was.get("before"), was.get("after"))}
        if a.until and time.time() >= a.until:
            emit({**row, "class": "not run"})
            continue
        f = w.unit_file(m["unit"])
        keep = open(f, encoding="utf-8").read()
        text = m3.applied(keep, m, bases.get(m["unit"]))
        if text is None:
            emit({**row, "class": "not applied"})
            continue
        open(f, "w", encoding="utf-8").write(text)
        try:
            if again is None:
                res = ask(w, m["def"], ASK, t0 + WALL)
            else:
                head, rows, sha, _ = w.dump(m["def"], WALL)
                res = {"sha": sha, "same_sha": was.get("sha") is None or sha == was["sha"], "class": was.get("class")}
                v = was.get("violation")
                if v:
                    r = next((r for r in rows if r["n"] == v["n"]), None)
                    pr = probes(head, r, v["nth"]) if r else None
                    st = w.prove(m["def"], pr[0], list(pr[1].values()), WALL)[0] if pr else {}
                    res["status"] = {kind: st.get(n) for kind, n in pr[1].items()} if pr else None
                    res["same_status"] = res["status"] == v["status"]
        finally:
            open(f, "w", encoding="utf-8").write(keep)
        emit({**row, **res, "seconds": round(time.monotonic() - t0, 1)})
    emit({"row": "end", "mutants": len(ms)})
    shutil.rmtree(w.dir, ignore_errors=True)
    print("END")


def cmd_control(a):
    emit = emitter(a.out)
    w = Work(a.bmb, a.dir)
    defs = w.defs()
    emit({"row": "base", "material": w.decl["name"], "files": w.files, "defs": len(defs), "control": True})
    for d in defs:
        t0 = time.monotonic()
        res = ask(w, d, BATCH, t0 + WALL)
        emit({"row": "control", "material": w.decl["name"], "def": d, **res, "seconds": round(time.monotonic() - t0, 1)})
    emit({"row": "end", "defs": len(defs)})
    shutil.rmtree(w.dir, ignore_errors=True)
    print("END")


def cmd_table(a):
    out, groups = {}, {}
    for path in a.rows:
        rows = [json.loads(l) for l in open(path, encoding="utf-8")]
        key = (rows[0]["material"], bool(rows[0].get("control")), bool(rows[0].get("again")))
        g = groups.setdefault(key, [rows[0]])
        g.extend(r for r in rows if r.get("row") in ("mutant", "control"))
    for (material, control, again), rows in groups.items():
        path = f"{material}{' control' if control else ''}{' again' if again else ''}"
        base = rows[0]
        body = rows[1:]
        if base.get("again"):
            out[path] = {"again": len(body), "different sha": sum(not r.get("same_sha", True) for r in body),
                         "violations proved again": sum("same_status" in r for r in body), "different status": sum(r.get("same_status") is False for r in body)}
            continue
        by, cls = {}, {}
        for r in body:
            cls[r["class"]] = cls.get(r["class"], 0) + 1
            e = by.setdefault(r["def"], {})
            e[r["class"]] = e.get(r["class"], 0) + 1
        nth = sorted(r["violation"]["nth"] for r in body if r.get("violation"))
        out[path] = {"material": base["material"], "control": bool(base.get("control")), "rows": len(body), "class": cls,
                     "violated": cls.get("violated", 0), "ctl verified": sum(r.get("ctl_verified", 0) for r in body),
                     "probes": sum(r.get("probes", 0) for r in body), "seconds": round(sum(r.get("seconds", 0) for r in body), 1),
                     "nth of the first violation": {"min": nth[0], "median": nth[len(nth) // 2], "max": nth[-1]} if nth else None,
                     "text differs from the earlier row": sum(r.get("same_text") is False for r in body), "by definition": by}
    print(json.dumps(out, indent=1, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "again"):
        r = sub.add_parser(name)
        r.add_argument("--bmb", required=True); r.add_argument("--dir", required=True); r.add_argument("--rows", required=True); r.add_argument("--out", required=True)
        r.add_argument("--shard", default="0/1", help="I/N: only the mutants whose index is I modulo N (several runs side by side)")
        r.add_argument("--until", type=float, default=0, help="seconds since the epoch: a mutant not started by then is written as `not run`")
    c = sub.add_parser("control")
    c.add_argument("--bmb", required=True); c.add_argument("--dir", required=True); c.add_argument("--out", required=True)
    t = sub.add_parser("table"); t.add_argument("rows", nargs="+")
    a = ap.parse_args()
    if a.cmd == "again":
        return cmd_run(a, again=True)
    return {"run": cmd_run, "control": cmd_control, "table": cmd_table}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
