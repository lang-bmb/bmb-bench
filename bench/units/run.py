#!/usr/bin/env python3
"""Mutated bodies run on bounded inputs, counting the violations of the contract.

  run.py run --bmb BMB --material port|pe --prior ROWS.jsonl --out OUT.jsonl [--only DEF:SITE] [--original-only] -- FILE..
      ROWS.jsonl holds the rows of the earlier measurement (bounded.py): of them, the mutants of class silent are made again by the same
      (def, site) (the row of `BMB mutate --def DEF FILE..`; its before and after must equal the earlier row's).
      First the original runs and gives the output for each input (the control: it must have no violation); then for each mutant an executable
      is built from the text of the mutated unit (`BMB emit-llvm --all-checks` and clang -O2) and runs on the same inputs.
      port: the unit built is the text of unit incremental cut down to two definitions (escape_with, unescape) and the items they
            reach by name (so that the whole port is not built for every mutant). When what is kept of a mutant's text equals what is kept
            of the original (the mutated site was not kept), the mutant is other.
      pe:   the package's unit as it is (with hex).
  run.py table OUT.jsonl..

Inputs (every one is run; there is no seed):
  port  the 19,608 texts of length 0 to 5 over seven characters (backslash, newline, space, n, s, a, é (two bytes)).
        escape_with with both values of spaces (39,216 runs), unescape once each (19,608 runs).
  pe    the 37,449 sequences of length 0 to 5 over eight bytes (%, 0, 9, F, a, g, 0x00, 0xff) (percent_decode),
        the 4,681 of length 0 to 4 with four sets (empty, all, percent, controls) (percent_encode, 18,724 runs).

Class of a mutant:
  nobuild  the text did not build (emit-llvm or clang failed)
  post     on some input the output breaks the postcondition (the checking functions below: the spec fns carried over line by line)
  trap     the run stopped at the check of an execution obligation (the exit code is not 0)
  hang     it did not end within the time limit (20 seconds a run)
  none     no violation on any input within the bounds (same: every output equals the original's; differs: some output differs)
  other    the mutant could not be made again (the row says why)
A mutant with different classes in different operations gets one in the order post > trap > hang, and each operation's own stays in the row.
Standard library only.
"""
import argparse, itertools, json, os, re, resource, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))


# ---- the checks of the postconditions (the spec fns carried over; a read out of range counts as false: the source guards each by a length) ----

def esc_width(b, spaces):
    return 2 if b == 92 or b == 10 or (spaces and b == 32) else 1

def esc_code(b):
    return 110 if b == 10 else 115 if b == 32 else 92

def esc_plainly(b):
    return 10 if b == 110 else 32 if b == 115 else 92

def esc_valid(b):
    return b in (92, 110, 115)

def esc_pos(s, k, spaces):
    return sum(esc_width(s[j], spaces) for j in range(k))

def esc_cell(e, s, k, spaces):
    p, w = esc_pos(s, k, spaces), esc_width(s[k], spaces)
    if p + w > len(e):
        return False
    return (e[p] == 92 and e[p + 1] == esc_code(s[k])) if w == 2 else e[p] == s[k]

def escapes(e, s, spaces):
    return len(e) == esc_pos(s, len(s), spaces) and all(esc_cell(e, s, k, spaces) for k in range(len(s)))

def esc_tok(e, n):
    t = 0
    for _ in range(n):
        t += 2 if t < len(e) and e[t] == 92 else 1
    return t

def esc_bad_at(e, n):
    t = esc_tok(e, n)
    return t < len(e) and e[t] == 92 and (t + 1 >= len(e) or not esc_valid(e[t + 1]))

def esc_malformed(e):
    # esc_tok grows by at least 1 for each n, so esc_bad_at is false once n is past len(e).
    return any(esc_bad_at(e, n) for n in range(len(e) + 1))

def esc_dcell(e, o, n):
    t = esc_tok(e, n)
    if t >= len(e):
        return False
    if e[t] == 92:
        return t + 1 < len(e) and esc_valid(e[t + 1]) and o[n] == esc_plainly(e[t + 1])
    return o[n] == e[t]

def unescapes(e, o):
    return esc_tok(e, len(o)) == len(e) and all(esc_dcell(e, o, k) for k in range(len(o)))

def esc_undone(e, r):
    return esc_malformed(e) if r is None else unescapes(e, r)

def val_of(c):
    return c - 55 if 65 <= c <= 70 else c - 87 if 97 <= c <= 102 else c - 48 if 48 <= c <= 57 else 16

def triple(t, i):
    return i + 2 < len(t) and t[i] == 37 and val_of(t[i + 1]) < 16 and val_of(t[i + 2]) < 16

def pe_pos(t, k):
    p = 0
    for _ in range(k):
        p += 3 if triple(t, p) else 1
    return p

def out_at(t, i):
    return val_of(t[i + 1]) * 16 + val_of(t[i + 2]) if triple(t, i) else t[i]

def decoded(t, v):
    if pe_pos(t, len(v)) != len(t):
        return False
    return all(pe_pos(t, k) < len(t) and v[k] == out_at(t, pe_pos(t, k)) for k in range(len(v)))

def digit(x, upper):
    return x + 48 if x < 10 else x + 55 if upper else x + 87

def encodes(bits, b):
    return b >= 128 or bits[b]

def width(bits, b):
    return 3 if encodes(bits, b) else 1

def elen(bits, x, n):
    return 0 if n == 0 or n > len(x) else sum(width(bits, x[j]) for j in range(n))

def piece_of(bits, b, t, o):
    if not (o < len(t) and t[o] == (37 if encodes(bits, b) else b)):
        return False
    return (not encodes(bits, b)) or (o + 2 < len(t) and t[o + 1] == digit(b // 16, True) and t[o + 2] == digit(b % 16, True))

def encoded(bits, x, t):
    n = len(x)
    return len(t) == elen(bits, x, n) and n <= len(t) and len(t) <= 3 * n and all(piece_of(bits, x[i], t, elen(bits, x, i)) for i in range(n))

SETS = {"empty": [False] * 128, "all": [True] * 128, "percent": [b == 37 for b in range(128)],
        "controls": [b < 32 or b == 127 for b in range(128)]}


# ---- inputs ----

def words(alpha, upto):
    return [b"".join(w) for n in range(upto + 1) for w in itertools.product(alpha, repeat=n)]

PORT_ALPHA = [b"\\", b"\n", b" ", b"n", b"s", b"a", "é".encode()]
PE_ALPHA = [bytes([b]) for b in (37, 48, 57, 70, 97, 103, 0, 255)]

def plan(material):
    """(name of the operation, arguments of the executable, inputs, postcondition(input, output) -> bool, the definition the operation measures)"""
    if material == "port":
        ws = words(PORT_ALPHA, 5)
        return [("escape_with/false", ["e0"], ws, lambda s, r: r is not None and escapes(r, s, False), "incremental::escape_with"),
                ("escape_with/true", ["e1"], ws, lambda s, r: r is not None and escapes(r, s, True), "incremental::escape_with"),
                ("unescape", ["u"], ws, esc_undone, "incremental::unescape")]
    d = words(PE_ALPHA, 5); e = words(PE_ALPHA, 4)
    ops = [("percent_decode", ["d"], d, lambda t, v: v is not None and decoded(t, v) and len(v) <= len(t), "percent_encoding::percent_decode")]
    for name, bits in SETS.items():
        ops.append((f"percent_encode/{name}", ["e", name], e,
                    (lambda bits: lambda x, t: t is not None and encoded(bits, x, t) and all(c < 128 for c in t))(bits),
                    "percent_encoding::percent_encode"))
    return ops


# ---- building and running ----

def sh(cmd, limit_kb=9000000, **kw):
    def lim():
        resource.setrlimit(resource.RLIMIT_AS, (limit_kb * 1024, limit_kb * 1024))
    return subprocess.run(cmd, capture_output=True, preexec_fn=lim, **kw)


def items(unit_text):
    """The text of a unit in normal form as (head lines, items, tail lines): an item is (name, text)."""
    lines = unit_text.split("\n")
    at = next(i for i, l in enumerate(lines) if l.startswith("mod "))
    head, body, out, cur = lines[:at + 1], lines[at + 1:], [], []
    tail = []
    for i, l in enumerate(body):
        if l == "}":
            tail = body[i:]; break
        cur.append(l)
        if l.startswith("    ") and not l.startswith("     ") and (l.endswith("}") or l.endswith(";")) and not l.startswith("    #["):
            text = "\n".join(x for x in cur if x.strip())
            m = re.search(r"(?m)^    (?:spec fn|proof fn|fn|const|struct|enum|type|trait|impl)\s+(\w+)", text)
            out.append((m.group(1) if m else "?", text)); cur = []
    return head, out, tail


def sliced(unit_text, roots):
    """The text of the unit with only roots and the items they reach by name (summary lines are not read when reach is computed)."""
    head, its, tail = items(unit_text)
    by = {}
    for n, t in its:
        by.setdefault(n, []).append(t)
    scan = {n: "\n".join(l for t in ts for l in t.split("\n") if not l.lstrip().startswith("#[summary")) for n, ts in by.items()}
    keep, todo = set(), list(roots)
    while todo:
        n = todo.pop()
        if n in keep or n not in by:
            continue
        keep.add(n)
        for m in by:
            if m not in keep and re.search(r"(?<![\.\w:])%s\b" % re.escape(m), scan[n]):
                todo.append(m)
    body = "\n\n".join(t for n, t in its if n in keep)
    return "\n".join(head) + "\n" + body + "\n" + "\n".join(tail), sorted(keep)


def build(bmb, sources, d):
    ll, exe = os.path.join(d, "p.ll"), os.path.join(d, "p")
    r = sh([bmb, "emit-llvm", "--all-checks", *sources, "-o", ll])
    if r.returncode != 0 or not os.path.exists(ll):
        return None, "emit-llvm: " + (r.stdout.decode(errors="replace") + r.stderr.decode(errors="replace"))[:400]
    r = sh(["clang", "-O2", "-Wno-override-module", "-o", exe, ll])
    if r.returncode != 0:
        return None, "clang: " + r.stderr.decode(errors="replace")[:400]
    return exe, None


def parse(line):
    if line == b"N":
        return None
    if line.startswith(b"S"):
        line = line[1:]
    return bytes.fromhex(line.decode())


def run_op(exe, args, inputs):
    """(status, outputs): the status is ok, trap (exit code) or hang."""
    data = b"".join(x.hex().encode() + b"\n" for x in inputs)
    def lim():
        resource.setrlimit(resource.RLIMIT_AS, (2000000 * 1024, 2000000 * 1024))
    try:
        p = subprocess.run([exe, *args], input=data, capture_output=True, timeout=20, preexec_fn=lim)
    except subprocess.TimeoutExpired as e:
        return {"status": "hang", "lines": len((e.stdout or b"").split(b"\n")) - 1}, None
    lines = p.stdout.split(b"\n")[:-1]
    if p.returncode != 0 or len(lines) != len(inputs):
        return {"status": "trap", "exit": p.returncode, "lines": len(lines), "stderr": p.stderr.decode(errors="replace")[-200:]}, None
    return {"status": "ok"}, [parse(l) for l in lines]


def judge(exe, ops, base):
    """For each operation: status, the number of inputs that break the postcondition and the first of them, the number of outputs that differ from the original."""
    res = {}
    for i, (name, args, inputs, post, _d) in enumerate(ops):
        st, outs = run_op(exe, args, inputs)
        if outs is not None:
            bad = [k for k in range(len(inputs)) if not post(inputs[k], outs[k])]
            st["post_violations"] = len(bad)
            if bad:
                o = outs[bad[0]]
                st["first"] = {"input": inputs[bad[0]].hex(), "output": None if o is None else o.hex()}
            if base is not None:
                st["differs"] = sum(1 for k in range(len(inputs)) if outs[k] != base[i][k])
        res[name] = (st, outs)
    return res


def klass(res):
    sts = [st for st, _ in res.values()]
    if any(s.get("post_violations", 0) > 0 for s in sts):
        return "post"
    if any(s["status"] == "trap" for s in sts):
        return "trap"
    if any(s["status"] == "hang" for s in sts):
        return "hang"
    return "none"


def unit_file(files, unit):
    hits = [f for f in files if re.search(r"(?m)^mod %s \{" % re.escape(unit), open(f).read())]
    if len(hits) != 1:
        raise SystemExit(f"unit {unit}: {len(hits)} files declare it")
    return hits[0]


def cmd_run(a):
    prior = [json.loads(l) for l in open(a.prior)]
    picked = [r for r in prior if r.get("row") == "mutant" and r.get("class") == "silent"]
    if a.only:
        d, s = a.only.rsplit(":", 1)
        picked = [r for r in picked if r["def"] == d and r["site"] == int(s)]
    ops_all = plan(a.material)
    drv = os.path.join(HERE, "drv_port.bmb" if a.material == "port" else "drv_pe.bmb")
    unit = "incremental" if a.material == "port" else "percent_encoding"
    target = unit_file(a.files, unit)
    roots = ["escape_with", "unescape"]
    out = open(a.out, "w")
    def emit(r):
        out.write(json.dumps(r, ensure_ascii=False) + "\n"); out.flush()
    tmp = tempfile.mkdtemp(prefix="brun-")

    def sources(text, d):
        """The files to build from the mutated (or the original) unit text. For port, the one cut-down unit and the driver."""
        if a.material == "port":
            cut, kept = sliced(text, roots)
            f = os.path.join(d, "incremental.bmb"); open(f, "w").write(cut)
            return [f, drv], cut, kept
        fs = []
        for g in a.files:
            h = os.path.join(d, os.path.basename(g))
            if g == target:
                open(h, "w").write(text)
            else:
                shutil.copy(g, h)
            fs.append(h)
        return fs + [drv], text, None

    # the original (control)
    d0 = os.path.join(tmp, "orig"); os.makedirs(d0)
    # The original too starts from the form a mutant's text has (the normal form of bmb fmt): the text of mutate is the unit's normal form.
    orig_text = open(target).read()
    src0, cut0, kept = sources(orig_text, d0)
    exe0, err = build(a.bmb, src0, d0)
    if exe0 is None:
        emit({"row": "setup", "error": err}); raise SystemExit("the original does not build: " + err)
    res0 = judge(exe0, ops_all, None)
    base = [res0[name][1] for name, *_ in ops_all]
    emit({"row": "setup", "material": a.material, "bmb": a.bmb, "prior": a.prior, "picked": len(picked), "kept": kept,
          "ops": {name: len(inputs) for name, _a, inputs, _p, _d in ops_all}})
    emit({"row": "original", "class": klass(res0), "ops": {n: st for n, (st, _) in res0.items()}})
    if any(b is None for b in base):
        raise SystemExit("the original did not run to the end")
    cache = {}
    for r in ([] if a.original_only else picked):
        d = r["def"]
        if d not in cache:
            p = sh([a.bmb, "mutate", "--def", d, *a.files])
            rows = [json.loads(l) for l in p.stdout.decode().splitlines() if l.strip()]
            cache[d] = {m["site"]: m for m in rows if "def" in m} if p.returncode == 0 else None
        ms = cache[d]
        row = {"row": "mutant", "def": d, "site": r["site"], "before": r["before"], "after": r["after"]}
        if ms is None or r["site"] not in ms:
            emit({**row, "class": "other", "why": "no such mutant"}); continue
        m = ms[r["site"]]
        if (m["before"], m["after"]) != (r["before"], r["after"]):
            emit({**row, "class": "other", "why": "the mutant differs", "now": [m["before"], m["after"]]}); continue
        dm = os.path.join(tmp, f"m{len(os.listdir(tmp))}"); os.makedirs(dm)
        t = time.time()
        srcs, cut, _k = sources(m["text"], dm)
        if cut == cut0:
            emit({**row, "class": "other", "why": "the mutated text is the original's"}); continue
        exe, err = build(a.bmb, srcs, dm)
        if exe is None:
            emit({**row, "class": "nobuild", "why": err}); continue
        # Only the operations that measure the mutated definition run (the operations of the other definition are the original's code).
        idx = [i for i, o in enumerate(ops_all) if o[4] == d]
        res = judge(exe, [ops_all[i] for i in idx], [base[i] for i in idx])
        k = klass(res)
        row["ops"] = {n: st for n, (st, _) in res.items()}
        if k == "none":
            row["sub"] = "differs" if any(st.get("differs", 0) > 0 for st, _ in res.values()) else "same"
        row["class"] = k; row["seconds"] = round(time.time() - t, 1)
        emit(row)
        shutil.rmtree(dm, ignore_errors=True)
    emit({"row": "end"})
    shutil.rmtree(tmp, ignore_errors=True)
    print("END")


def cmd_table(a):
    print("| Material | Mutants | Did not build (nobuild) | Postcondition broken (post) | Stopped at a check (trap) | Did not end (hang) | No violation: same output | No violation: output differs | Other | Original |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for f in a.rows:
        rows = [json.loads(l) for l in open(f)]
        ms = [r for r in rows if r.get("row") == "mutant"]
        o = next((r for r in rows if r.get("row") == "original"), {})
        n = lambda k, s=None: sum(1 for r in ms if r.get("class") == k and (s is None or r.get("sub") == s))
        done = "" if rows[-1].get("row") == "end" else " (did not finish)"
        ov = sum(st.get("post_violations", 0) for st in o.get("ops", {}).values())
        print(f"| `{os.path.basename(f)}`{done} | {len(ms)} | {n('nobuild')} | {n('post')} | {n('trap')} | {n('hang')} | {n('none', 'same')} | {n('none', 'differs')} | {n('other')} | {o.get('class')}, violations {ov} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--bmb", required=True); r.add_argument("--material", required=True, choices=["port", "pe"])
    r.add_argument("--prior", required=True); r.add_argument("--out", required=True); r.add_argument("--only"); r.add_argument("--original-only", action="store_true")
    r.add_argument("files", nargs="+")
    t = sub.add_parser("table"); t.add_argument("rows", nargs="+")
    a = ap.parse_args()
    {"run": cmd_run, "table": cmd_table}[a.cmd](a)
