#!/usr/bin/env python3
"""The first measure of H-REUSE-L (README.md): how many definitions were
written although an earlier one already did what they promise. No model.

    count.py bmb  LANG_BMB OUT.json   the port (selfhost/), with probes through the proof gate
    count.py rust LANG_BMB OUT.json   the Rust original (compiler/src/), by signature
    count.py report BMB.json RUST.json

`bmb` reads BMB (the compiler, default LANG_BMB/target/release/bmb) and
BMB_CACHE (a proof cache of the port, default LANG_BMB/target/port-proof; it
is copied, not written).
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def blame_times(root: Path, rel: str) -> list[int]:
    """Author time of each line of a file at HEAD (index 0 is line 1)."""
    out = subprocess.run(["git", "-C", str(root), "blame", "--line-porcelain", "HEAD", "--", rel],
                         capture_output=True, text=True, check=True).stdout
    return [int(line.split()[1]) for line in out.splitlines() if line.startswith("author-time ")]


def split_top(text: str, sep: str = ",") -> list[str]:
    """Split at separators outside brackets."""
    parts, depth, cur = [], 0, ""
    k = 0
    while k < len(text):
        ch = text[k]
        if ch in "([<{":
            depth += 1
        elif ch in ")]}" or (ch == ">" and text[k - 1] != "-"):
            depth -= 1
        if ch == sep and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
        k += 1
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts]


def parse_signature(sig: str):
    """`fn name<G>(a: A, b: B) -> (r: R)` as (name, generics, [(name, type)], result name, result type)."""
    m = re.match(r"fn\s+([A-Za-z_0-9]+)", sig)
    name = m.group(1)
    rest = sig[m.end():]
    generics = ""
    if rest.startswith("<"):
        depth = 0
        for k, ch in enumerate(rest):
            depth += ch == "<"
            depth -= ch == ">" and rest[k - 1] != "-"
            if depth == 0:
                generics, rest = rest[: k + 1], rest[k + 1:]
                break
    assert rest.startswith("("), sig
    depth = 0
    for k, ch in enumerate(rest):
        depth += ch == "("
        depth -= ch == ")"
        if depth == 0:
            params_text, rest = rest[1:k], rest[k + 1:]
            break
    params = []
    for p in split_top(params_text):
        pn, pt = p.split(":", 1)
        params.append((pn.strip(), pt.strip()))
    rest = rest.strip()
    rname, rtype = None, "()"
    if rest.startswith("->"):
        rest = rest[2:].strip()
        m = re.match(r"\(([a-z_][A-Za-z_0-9]*)\s*:\s*(.*)\)$", rest)
        if m:
            rname, rtype = m.group(1), m.group(2).strip()
        else:
            rtype = rest
    return name, generics, params, rname, rtype


WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9]*(?:::[A-Za-z_][A-Za-z_0-9]*)*")


def canon_type(text: str, unit: str, types: set[str], tparams: set[str]) -> str:
    """A type with the names of the unit's own types written by full path."""
    def one(m):
        w = m.group(0)
        if w in tparams:
            return w
        if f"{unit}::{w}" in types:
            return f"{unit}::{w}"
        return w
    return WORD.sub(one, text)


def unit_of(path: str, units: set[str]) -> str:
    segs = path.split("::")
    for k in range(len(segs) - 1, 0, -1):
        if "::".join(segs[:k]) in units:
            return "::".join(segs[:k])
    return segs[0]


def halves(defs, flag):
    """Share of the flagged in all, in the earlier half and in the later half of the order."""
    order = sorted(defs, key=lambda d: (d["time"], d["path"]))
    mid = len(order) // 2
    share = lambda xs: [sum(1 for d in xs if flag(d)), len(xs)]
    return {"all": share(order), "earlier": share(order[:mid]), "later": share(order[mid:])}


def bmb(root: Path, out: Path) -> int:
    exe = os.environ.get("BMB", str(root / "target/release/bmb"))
    cache_src = Path(os.environ.get("BMB_CACHE", str(root / "target/port-proof")))
    work = Path(tempfile.mkdtemp(prefix="reuse-"))
    cache = work / "cache"
    shutil.copytree(cache_src, cache)
    files = sorted(str(p) for p in (root / "selfhost").glob("*.bmb"))
    run = lambda *a: subprocess.run([exe, *a], capture_output=True, text=True)
    r = run("map", "--cache", str(cache), "L1", *files)
    rows = [json.loads(line) for line in r.stdout.splitlines()[1:]]
    r = run("map", "--cache", str(cache), "L0", *files)
    units = {x["path"] for x in map(json.loads, r.stdout.splitlines()[1:]) if x.get("kind") == "unit"}
    types = {x["path"] for x in rows if x["def_kind"] in ("struct", "enum", "trait")}
    blame = {}

    def when(x):
        rel = "lib/" + x["file"] if x["file"].startswith("std/") else os.path.relpath(x["file"], root)
        if rel not in blame:
            blame[rel] = blame_times(root, rel)
        return blame[rel][x["line"] - 1]

    defs = []
    for x in rows:
        if x["def_kind"] != "fn":
            continue
        unit = unit_of(x["path"], units)
        name, generics, params, rname, rtype = parse_signature(x["signature"])
        tparams = set(re.findall(r"[<,]\s*([A-Za-z_][A-Za-z_0-9]*)", generics))
        ct = lambda t: canon_type(t, unit, types, tparams)
        defs.append({
            "path": x["path"], "unit": unit, "file": x["file"], "time": when(x), "own": not x["file"].startswith("std/"),
            "key": json.dumps([generics, [ct(t) for _, t in params], ct(rtype)]),
            "contract": any(e.strip() != "true" for e in x["ensures"]),
            "row": x, "params": params, "generics": generics,
        })
    by_path = {d["path"]: d for d in defs}
    # Same form: the compiler's duplicates query.
    r = run("query", "--cache", str(cache), "duplicates", "--", *files)
    for g in map(json.loads, r.stdout.splitlines()[1:]):
        if not isinstance(g.get("defs"), list):
            continue  # the summary row
        group = [by_path[p] for p in g["defs"] if p in by_path]
        for d in group:
            d["same_form"] = sorted(c["path"] for c in group if c["time"] < d["time"])
    by_key = collections.defaultdict(list)
    for d in defs:
        by_key[d["key"]].append(d)
    for d in defs:
        d.setdefault("same_form", [])
        d["same_signature"] = sorted(c["path"] for c in by_key[d["key"]] if c["time"] < d["time"])
    # Probes: D's signature, effects and contract over a call of C.
    probes = []
    for d in defs:
        if not (d["own"] and d["contract"]):
            continue
        for c in by_key[d["key"]]:
            if c is not d:
                probes.append({"d": d["path"], "c": c["path"], "earlier": c["time"] < d["time"]})
    t0 = time.process_time()
    c0 = os.times()
    verdicts = run_probes(exe, cache, work, files, by_path, units, probes)
    cpu = os.times()
    cpu_s = (cpu.children_user + cpu.children_system) - (c0.children_user + c0.children_system)
    for p, v in zip(probes, verdicts):
        p["verdict"] = v
    for d in defs:
        d["satisfied_by"] = sorted(p["c"] for p in probes if p["d"] == d["path"] and p["earlier"] and p["verdict"] == "verified")
        d["satisfied_by_any_time"] = sorted(p["c"] for p in probes if p["d"] == d["path"] and p["verdict"] == "verified")
    own = [d for d in defs if d["own"]]
    result = {
        "commit": subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
        "executable_definitions": len(own),
        "candidates_from_the_standard_library": len(defs) - len(own),
        "with_ensures": halves(own, lambda d: d["contract"]),
        "same_form": halves(own, lambda d: d["same_form"]),
        "same_signature": halves(own, lambda d: d["same_signature"]),
        "satisfies_contract": halves(own, lambda d: d["satisfied_by"]),
        "reusable": halves(own, lambda d: d["same_form"] or d["satisfied_by"]),
        "probes": len(probes), "probes_verified": sum(v == "verified" for v in verdicts),
        "probe_verdicts": dict(collections.Counter(verdicts)), "probe_cpu_s": round(cpu_s, 1),
        "defs": [{k: d[k] for k in ("path", "time", "contract", "same_form", "same_signature", "satisfied_by", "satisfied_by_any_time")}
                 for d in own if d["same_form"] or d["contract"]],
        "probe_rows": probes,
    }
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(work)
    print(json.dumps({k: v for k, v in result.items() if k not in ("defs", "probe_rows")}, indent=1))
    return 0


def probe_text(n: int, d, c) -> str:
    x = d["row"]
    name, generics, params, rname, rtype = parse_signature(x["signature"])
    ren = lambda t: re.sub(r"\bself\b", "self0", t)
    ps = ", ".join(f"{ren(pn)}: {pt}" for pn, pt in params)
    ret = "" if rtype == "()" and rname is None else (f" -> ({rname}: {rtype})" if rname else f" -> {rtype}")
    lines = [f"    #[effects({x['effects']})]"]
    if x["uses"]:
        lines.append(f"    #[uses({', '.join(x['uses'])})]")
    lines.append(f"    fn reuse_probe_{n}{generics}({ps}){ret}")
    lines += [f"        requires {ren(e)}," for e in x["requires"]]
    lines += [f"        ensures {ren(e)}," for e in x["ensures"]]
    args = ", ".join(ren(pn) for pn, _ in params)
    lines.append(f"    {{ {c['path']}({args}) }}")
    return "\n".join(lines) + "\n"


def run_probes(exe, cache, work, files, by_path, units, probes):
    """Each probe's verdict: verified, failed, or rejected (it does not check)."""
    verdicts = [None] * len(probes)
    src = {f: Path(f).read_text(encoding="utf-8") for f in files}
    live = []
    for n, p in enumerate(probes):
        d, c = by_path[p["d"]], by_path[p["c"]]
        f = next((f for f in files if f.endswith("/" + d["file"].split("/")[-1])), None)
        if f is None or d["unit"] != Path(f).stem or not src[f].rstrip().endswith("}"):
            verdicts[n] = "not probed"
            continue
        live.append((n, f, probe_text(n, d, c), d["unit"]))
    tmp = work / "src"
    while live:
        tmp.mkdir(exist_ok=True)
        where = {}  # (file name, line) -> probe
        for f in files:
            text = src[f].rstrip()
            body = text[: text.rindex("}")]
            line = body.count("\n") + 1
            for n, pf, t, _ in live:
                if pf == f:
                    for k in range(t.count("\n")):
                        where[(Path(f).name, line + k)] = n
                    body += t
                    line += t.count("\n")
            (tmp / Path(f).name).write_text(body + "}\n", encoding="utf-8")
        args = [a for n, _, _, u in live for a in ("--def", f"{u}::reuse_probe_{n}")]
        r = subprocess.run([exe, "verify", "--cache", str(cache), *args, *sorted(str(p) for p in tmp.glob("*.bmb"))],
                           capture_output=True, text=True)
        out = [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
        status = {x["def"]: x["status"] for x in out if "def" in x and "status" in x}
        bad = set()
        for x in out:
            if x.get("severity") == "error" and "def" not in x:
                n = where.get((Path(x.get("file", "")).name, x.get("line")))
                if n is not None and not any(f"reuse_probe_{n}" == s.split("::")[-1] for s in status):
                    bad.add(n)
        if status:
            for n, _, _, u in live:
                verdicts[n] = status.get(f"{u}::reuse_probe_{n}", "failed")
            break
        if not bad:
            sys.exit("reuse: the program with the probes does not check, and no probe is named:\n" + r.stdout[:2000] + r.stderr[:500])
        for n in bad:
            verdicts[n] = "rejected"
        live = [x for x in live if x[0] not in bad]
        print(f"reuse: {len(bad)} probes rejected by the checker, {len(live)} left", file=sys.stderr)
    return verdicts


def blank_rust(text: str) -> str:
    """Rust source with comments, strings and char literals blanked, positions kept."""
    out = list(text)
    k, n = 0, len(text)

    def blank(a, b):
        for j in range(a, b):
            if out[j] != "\n":
                out[j] = " "

    while k < n:
        two = text[k:k + 2]
        if two == "//":
            e = text.find("\n", k)
            e = n if e < 0 else e
            blank(k, e)
            k = e
        elif two == "/*":
            depth, j = 1, k + 2
            while j < n and depth:
                if text[j:j + 2] == "/*":
                    depth, j = depth + 1, j + 2
                elif text[j:j + 2] == "*/":
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            blank(k, j)
            k = j
        elif text[k] == '"' or (text[k] in "rb" and re.match(r'(?:b?r#*"|b")', text[k:k + 6]) and (k == 0 or not (text[k - 1].isalnum() or text[k - 1] == "_"))):
            m = re.match(r'b?r(#*)"', text[k:])
            if m:
                end = '"' + m.group(1)
                e = text.find(end, k + m.end())
                e = n if e < 0 else e + len(end)
            else:
                j = text.index('"', k) + 1
                while j < n and text[j] != '"':
                    j += 2 if text[j] == "\\" else 1
                e = j + 1
            blank(k, e)
            k = e
        elif text[k] == "'":
            m = re.match(r"'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F]+\}|.)|[^'\\])'", text[k:])
            if m:
                blank(k, k + m.end())
                k += m.end()
            else:
                k += 1  # a lifetime
        else:
            k += 1
    return "".join(out)


def match_close(text: str, at: int, open_ch: str, close_ch: str) -> int:
    """Position after the bracket that closes the one at `at`."""
    depth = 0
    for j in range(at, len(text)):
        ch = text[j]
        if ch == open_ch:
            depth += 1
        elif ch == close_ch and not (close_ch == ">" and text[j - 1] in "-="):
            depth -= 1
            if depth == 0:
                return j + 1
    return len(text)


def rust_type(t: str, self_ty: str) -> str:
    t = re.sub(r"\bSelf\b", self_ty, t) if self_ty else t
    t = re.sub(r"'[a-z_]+\s*", "", t)                       # lifetimes
    t = re.sub(r"\b(?:[a-z_][a-z_0-9]*::)+", "", t)          # module paths: the last segment
    return re.sub(r"\s+", " ", t).strip()


def rust_functions(text: str):
    """(line, name, key) of each function outside test modules."""
    src = blank_rust(text)
    skip = []
    for m in re.finditer(r"#\[cfg\(test\)\]\s*(?:pub\s+)?mod\s+\w+\s*\{", src):
        skip.append((m.start(), match_close(src, m.end() - 1, "{", "}")))
    impls = []
    for m in re.finditer(r"\bimpl\b", src):
        j = m.end()
        if src[j:j + 1] == "<":
            j = match_close(src, j, "<", ">")
        e = src.find("{", j)
        if e < 0:
            continue
        head = src[j:e]
        head = head.split(" where ")[0]
        ty = head.split(" for ")[-1].strip()
        impls.append((e, match_close(src, e, "{", "}"), re.sub(r"\s+", " ", ty)))
    found = []
    for m in re.finditer(r"\bfn\s+([A-Za-z_][A-Za-z_0-9]*)", src):
        if any(a <= m.start() < b for a, b in skip):
            continue
        j = m.end()
        generics = ""
        if src[j:j + 1] == "<":
            e = match_close(src, j, "<", ">")
            generics, j = src[j:e], e
        if src[j:j + 1] != "(":
            continue
        e = match_close(src, j, "(", ")")
        params_text, rest = src[j + 1:e - 1], src[e:]
        stop = re.search(r"[{;]|\bwhere\b", rest)
        ret = rest[: stop.start()] if stop else ""
        ret = ret.strip()
        ret = ret[2:].strip() if ret.startswith("->") else "()"
        inner = [ty for a, b, ty in impls if a <= m.start() < b]
        self_ty = inner[-1] if inner else ""
        types = []
        for p in split_top(params_text):
            q = re.sub(r"^mut\s+", "", p.strip())
            if re.fullmatch(r"&?\s*(?:'[a-z_]+\s+)?(?:mut\s+)?self", q):
                types.append(rust_type(q.replace("self", "Self"), self_ty))
            elif ":" in q:
                types.append(rust_type(q.split(":", 1)[1], self_ty))
        generics = re.sub(r"\s+", " ", re.sub(r"'[a-z_]+\s*,?\s*", "", generics))
        generics = "" if generics in ("<>", "< >") else generics
        key = json.dumps([generics, types, rust_type(ret, self_ty)])
        found.append((src.count("\n", 0, m.start()) + 1, m.group(1), key))
    return found


def rust(root: Path, out: Path) -> int:
    defs = []
    for f in sorted((root / "compiler/src").rglob("*.rs")):
        rel = str(f.relative_to(root))
        times = blame_times(root, rel)
        for line, name, key in rust_functions(f.read_text(encoding="utf-8")):
            defs.append({"path": f"{rel}:{line}:{name}", "time": times[line - 1], "key": key})
    by_key = collections.defaultdict(list)
    for d in defs:
        by_key[d["key"]].append(d)
    for d in defs:
        d["same_signature"] = any(c["time"] < d["time"] for c in by_key[d["key"]])
    result = {
        "commit": subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
        "functions": len(defs),
        "same_signature": halves(defs, lambda d: d["same_signature"]),
    }
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 0


def report(b: Path, r: Path) -> int:
    b, r = json.loads(b.read_text(encoding="utf-8")), json.loads(r.read_text(encoding="utf-8"))
    pct = lambda x: f"{x[0]} of {x[1]} ({100 * x[0] / max(x[1], 1):.1f}%)"
    print("| | All | Earlier half | Later half |\n| --- | --- | --- | --- |")
    for name, row in [("BMB: carries an `ensures` clause", b["with_ensures"]), ("BMB: same form as an earlier definition", b["same_form"]),
                      ("BMB: an earlier definition satisfies its contract (proved)", b["satisfies_contract"]),
                      ("**BMB: reusable (upper bound)**", b["reusable"]),
                      ("BMB: same signature as an earlier definition", b["same_signature"]),
                      ("Rust: same signature as an earlier function", r["same_signature"])]:
        print(f"| {name} | {pct(row['all'])} | {pct(row['earlier'])} | {pct(row['later'])} |")
    print(f"\nProbes: {b['probes']} ({b['probe_verdicts']}), {b['probe_cpu_s']} s of CPU.")
    return 0


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "bmb":
        return bmb(Path(sys.argv[2]).resolve(), Path(sys.argv[3]))
    if len(sys.argv) == 4 and sys.argv[1] == "rust":
        return rust(Path(sys.argv[2]).resolve(), Path(sys.argv[3]))
    if len(sys.argv) == 4 and sys.argv[1] == "report":
        return report(Path(sys.argv[2]), Path(sys.argv[3]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
