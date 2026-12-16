#!/usr/bin/env python3
"""Functions of the same canonical form in real Rust crates (README.md, "The
same form in real crates"). No model: it counts the rows `rs-canon rows`
prints (rs-canon/), one per function with a body, with the hash of its form
at three levels (K0, K1, K1').

    crates.py count ROWS.jsonl [OUT.json]
    crates.py report OUT.json

Per level and per threshold (`all`: every function; `over`: the body has at
least 3 statements or at least 20 expression nodes):

- *with a twin*: the functions whose form another function has, (within) in
  the same crate, (across) in another crate, over the functions counted;
- *foldable*: per group of one form its size less one, summed, over the
  functions counted: (within) the groups of each crate, (pooled) the groups of
  all crates taken as one, (across) the difference, which is per form the
  number of crates that hold it less one;
- the same for the functions that are not trivial (a trivial function's body
  is one expression with at most one callee), over all functions counted and
  over those that are not trivial;
- the same split by `has_unsafe` and by `has_macro_call` (twins are looked
  for among all functions counted; the split is over whose twin it is);
- the sizes of the groups, and the ten largest groups with one place each.

Twins are looked for among the functions the threshold keeps. The verdict
words are read from K1 over the threshold: within a crate at least 5% is
"overlaps", under 2% "does not overlap"; across crates at least 2% and under
0.5%; between the two "not separated". Standard library only.
"""
import collections
import json
import sys
from pathlib import Path

LEVELS = ("k0", "k1", "k1p")
MIN_STMTS, MIN_EXPRS = 3, 20
# (overlaps at or above, does not overlap under), in parts of a thousand.
LINES = {"within": (50, 20), "across": (20, 5)}
WORDS = ("overlaps", "does not overlap", "not separated")


def over(r):
    """The size threshold: at least 3 statements of the body block, or at
    least 20 expression nodes."""
    return r["stmts"] >= MIN_STMTS or r["exprs"] >= MIN_EXPRS


def word(n, d, line):
    """The verdict word for n of d against a line (exact arithmetic)."""
    hi, lo = line
    if d == 0:
        return WORDS[2]
    if 1000 * n >= hi * d:
        return WORDS[0]
    if 1000 * n < lo * d:
        return WORDS[1]
    return WORDS[2]


def share(n, d):
    return round(n / d, 6) if d else None


def part(fns, twin_within, twin_across, keep):
    """The counts over the functions `keep` holds (indices into fns)."""
    n = len(keep)
    w = sum(1 for i in keep if twin_within[i])
    a = sum(1 for i in keep if twin_across[i])
    e = sum(1 for i in keep if twin_within[i] or twin_across[i])
    return {"functions": n, "twin_within": w, "twin_across": a, "twin_either": e,
            "share_within": share(w, n), "share_across": share(a, n), "share_either": share(e, n)}


def cell(fns, level):
    """The counts of one level over the functions given."""
    n = len(fns)
    by_form = collections.defaultdict(list)
    for i, r in enumerate(fns):
        by_form[r[level]].append(i)
    twin_within, twin_across = [False] * n, [False] * n
    fold_within = fold_pooled = 0
    for members in by_form.values():
        per_crate = collections.Counter(fns[i]["crate"] for i in members)
        fold_pooled += len(members) - 1
        fold_within += sum(c - 1 for c in per_crate.values())
        for i in members:
            twin_within[i] = per_crate[fns[i]["crate"]] > 1
            twin_across[i] = len(per_crate) > 1
    everything = range(n)
    out = part(fns, twin_within, twin_across, everything)
    out["forms"] = len(by_form)
    out["foldable"] = {"within": fold_within, "pooled": fold_pooled, "across": fold_pooled - fold_within,
                       "share_within": share(fold_within, n), "share_pooled": share(fold_pooled, n),
                       "share_across": share(fold_pooled - fold_within, n)}
    hard = [i for i in everything if not fns[i]["trivial"]]
    nt = part(fns, twin_within, twin_across, hard)
    # Beside the share over the functions that are not trivial, the share over
    # all functions counted (the BMB side divides so).
    nt["share_within_of_all"] = share(nt["twin_within"], n)
    nt["share_across_of_all"] = share(nt["twin_across"], n)
    hard_set = set(hard)
    fw = fp = 0
    for members in by_form.values():
        m = [i for i in members if i in hard_set]
        if m:
            fp += len(m) - 1
            fw += sum(c - 1 for c in collections.Counter(fns[i]["crate"] for i in m).values())
    nt["foldable"] = {"within": fw, "pooled": fp, "across": fp - fw}
    out["not_trivial"] = nt
    out["split"] = {
        flag: {str(v).lower(): part(fns, twin_within, twin_across, [i for i in everything if bool(fns[i][flag]) == v])
               for v in (False, True)}
        for flag in ("has_unsafe", "has_macro_call")
    }
    out["by_kind"] = {k: part(fns, twin_within, twin_across, [i for i in everything if fns[i]["kind"] == k])
                      for k in sorted({r["kind"] for r in fns})}
    out["by_crate"] = {c: part(fns, twin_within, twin_across, [i for i in everything if fns[i]["crate"] == c])
                       for c in sorted({r["crate"] for r in fns})}
    sizes = collections.Counter(len(m) for m in by_form.values())
    out["group_sizes"] = {str(s): sizes[s] for s in sorted(sizes)}
    sizes_within = collections.Counter(
        c for members in by_form.values() for c in collections.Counter(fns[i]["crate"] for i in members).values())
    out["group_sizes_within"] = {str(s): sizes_within[s] for s in sorted(sizes_within)}
    # The largest groups: by size, then by the place of the first member, so
    # that the list does not depend on the order of the rows.
    place = lambda i: (fns[i]["crate"], fns[i]["file"], fns[i]["line"], fns[i]["path"])
    groups = sorted(((form, sorted(members, key=place)) for form, members in by_form.items() if len(members) > 1),
                    key=lambda g: (-len(g[1]), place(g[1][0])))
    out["largest"] = []
    for form, members in groups[:10]:
        first = fns[members[0]]
        per_crate = collections.Counter(fns[i]["crate"] for i in members)
        out["largest"].append({
            "form": form, "size": len(members), "crates": len(per_crate),
            "per_crate": dict(sorted(per_crate.items())),
            "trivial": first["trivial"],
            "kinds": dict(sorted(collections.Counter(fns[i]["kind"] for i in members).items())),
            "names": dict(collections.Counter(fns[i]["name"] for i in members).most_common(5)),
            "first": {"crate": first["crate"], "file": first["file"], "line": first["line"], "path": first["path"],
                      "stmts": first["stmts"], "exprs": first["exprs"]},
        })
    return out


def count(rows):
    """The whole result from the rows of rs-canon."""
    fns = [r for r in rows if r.get("row") == "fn"]
    crates = sorted({r["crate"] for r in rows if "crate" in r})
    other = lambda kind: [r for r in rows if r.get("row") == kind]
    per_crate = {}
    for c in crates:
        mine = [r for r in fns if r["crate"] == c]
        files = [r for r in other("file") if r["crate"] == c]
        per_crate[c] = {
            "functions": len(mine), "over": sum(over(r) for r in mine), "trivial": sum(r["trivial"] for r in mine),
            "has_unsafe": sum(r["has_unsafe"] for r in mine), "has_macro_call": sum(r["has_macro_call"] for r in mine),
            "files": len(files), "test_functions_left_out": sum(r["test_fns"] for r in files),
            "without_body": sum(r["bodiless"] for r in files), "item_macros": sum(r["item_macros"] for r in files),
            "skipped_files": sum(1 for r in other("skipped_file") if r["crate"] == c),
            "parse_errors": sum(1 for r in other("parse_error") if r["crate"] == c),
            "has_src": all(r["has_src"] for r in other("crate") if r["crate"] == c),
        }
    result = {
        "threshold": {"min_statements": MIN_STMTS, "min_expression_nodes": MIN_EXPRS},
        "lines_per_thousand": {k: {"overlaps_from": v[0], "does_not_overlap_under": v[1]} for k, v in LINES.items()},
        "crates": per_crate,
        "functions": len(fns),
        "parse_errors": [{"crate": r["crate"], "file": r["file"], "error": r["error"]} for r in other("parse_error")],
        "skipped_files": [{"crate": r["crate"], "file": r["file"], "reason": r["reason"]} for r in other("skipped_file")],
        "levels": {},
    }
    kept = {"all": fns, "over": [r for r in fns if over(r)]}
    for level in LEVELS:
        result["levels"][level] = {t: cell(kept[t], level) for t in ("all", "over")}
    k1 = result["levels"]["k1"]["over"]
    result["verdict"] = {
        "on": "k1, over the threshold",
        "functions": k1["functions"],
        "within": {"twins": k1["twin_within"], "share": k1["share_within"],
                   "word": word(k1["twin_within"], k1["functions"], LINES["within"])},
        "across": {"twins": k1["twin_across"], "share": k1["share_across"],
                   "word": word(k1["twin_across"], k1["functions"], LINES["across"])},
    }
    return result


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "0/0"


def report(result) -> str:
    L = ["| Level | Functions | Twin in the same crate | Twin in another crate | Foldable within | Foldable across | Not trivial | of those, twin within | twin across |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    names = {"k0": "K0", "k1": "K1", "k1p": "K1'"}
    for t in ("all", "over"):
        for level in LEVELS:
            c = result["levels"][level][t]
            n, nt = c["functions"], c["not_trivial"]
            L.append(f"| {names[level]}, {'every function' if t == 'all' else 'over the threshold'} | {n} | {pct(c['twin_within'], n)} | "
                     f"{pct(c['twin_across'], n)} | {pct(c['foldable']['within'], n)} | {pct(c['foldable']['across'], n)} | "
                     f"{nt['functions']} | {pct(nt['twin_within'], nt['functions'])} | {pct(nt['twin_across'], nt['functions'])} |")
    v = result["verdict"]
    L += ["", f"K1 over the threshold, {v['functions']} functions: within a crate {pct(v['within']['twins'], v['functions'])}, "
              f"**{v['within']['word']}** (lines 5% and 2%); across crates {pct(v['across']['twins'], v['functions'])}, "
              f"**{v['across']['word']}** (lines 2% and 0.5%).", "",
          "| Crate | Functions | over the threshold | trivial | `unsafe` | macro call | test functions left out | files that do not parse |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for c, p in result["crates"].items():
        L.append(f"| `{c}` | {p['functions']} | {p['over']} | {p['trivial']} | {p['has_unsafe']} | {p['has_macro_call']} | "
                 f"{p['test_functions_left_out']} | {p['parse_errors']} |")
    for level in LEVELS:
        L += ["", f"The largest groups at {names[level]}, over the threshold:", ""]
        for g in result["levels"][level]["over"]["largest"]:
            f = g["first"]
            L.append(f"- {g['size']} in {g['crates']} crate(s): `{f['crate']}` `{f['file']}:{f['line']}` `{f['path']}`"
                     f" ({', '.join(f'{k} {n}' for k, n in g['kinds'].items())})")
    return "\n".join(L)


def read_rows(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError as e:
                    sys.exit(f"crates: {path}:{n}: {e}")
    return rows


def main(argv):
    if len(argv) in (3, 4) and argv[1] == "count":
        result = count(read_rows(argv[2]))
        text = json.dumps(result, indent=1, sort_keys=True) + "\n"
        if len(argv) == 4:
            Path(argv[3]).write_text(text, encoding="utf-8")
            print(report(result))
        else:
            sys.stdout.write(text)
        return 0
    if len(argv) == 3 and argv[1] == "report":
        print(report(json.loads(Path(argv[2]).read_text(encoding="utf-8"))))
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
