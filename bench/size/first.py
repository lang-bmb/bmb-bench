#!/usr/bin/env python3
"""Does a definition pass the gate as first written, by its size (README.md).
A count over the recorded sessions of earlier runs. No model, no compiler.

    first.py count BENCH OUT.jsonl     write one row per first submission, print the report
    first.py report OUT.jsonl

BENCH is the `bench` directory. The sessions are every
`*.sessions/*.json.gz` under it, without the runs of `bnb` (navigation only)
and the runs whose name ends in `-rust` or `-verus` (the other arms).

  * A *submission* is an executable definition (`fn`, not `spec fn` or
    `proof fn`) in the text of a writing call: `tx_put` and `write` (the
    argument `code`, in the unit `unit`), and `write_file` of a path that
    ends in `.bmb` (the argument `content`; the unit is the nearest `mod`
    above). `edit_ast` is not text and is counted apart, as are the
    sessions with no submission. Only the first time a session writes a
    path counts.
  * Its *size* is the lines and bytes of its text as submitted, from the
    first attribute directly above `fn` to the brace that closes the body.
  * Its *verdict* is its row (`"def"`, `"status"`) in the first judging
    result after the submission: the result of `verify`, of `tx_commit`,
    and of a `write` itself (it commits at once). `verified` is a pass,
    `failed` a fail. No verdict when the path is written again first
    (`rewritten`), when that result is an error without a row for the
    definition (`rejected`: the refusal is the submission's, not one
    definition's; a later `write` that is refused is refused for its own
    text and is passed over), or when the session ends first (`none`). A judging
    result that is accepted and has no row for the definition (a commit
    that proves nothing of it) is passed over, and the next one is read.
  * The lines are cut in five at the 20th, 40th, 60th and 80th percentile
    of the submissions that have a verdict; definitions of one length are
    not split, so the five parts are not equal.
"""
import collections
import gzip
import json
import re
import sys
from pathlib import Path

WRITES = ("tx_put", "write", "write_file")
JUDGES = ("verify", "tx_commit", "write")
ITEM = re.compile(r"(#\[|pub\b|fn\b|spec\b|proof\b|struct\b|enum\b|mod\b|impl\b|trait\b|const\b|type\b|use\b|//|\})")
FN = re.compile(r"^[ \t]*(?:pub(?:\([a-z]+\))?[ \t]+)?fn[ \t]+([A-Za-z_][A-Za-z0-9_]*)", re.M)
MOD = re.compile(r"^[ \t]*(?:pub[ \t]+)?mod[ \t]+([A-Za-z_][A-Za-z0-9_]*)", re.M)


def skip(text, i):
    """The index after the string, character or comment that starts at i,
    or i when none does."""
    if text.startswith("//", i):
        j = text.find("\n", i)
        return len(text) if j < 0 else j
    if text[i] == '"':
        j = i + 1
        while j < len(text) and text[j] != '"':
            j += 2 if text[j] == "\\" else 1
        return min(j + 1, len(text))
    if text[i] == "'":
        m = re.match(r"'(\\.[^']*|[^'\\])'", text[i:])
        return i + m.end() if m else i
    return i


def group_end(text, i):
    """text[i] is `{`: the index after its closing brace, or None."""
    depth = 0
    while i < len(text):
        j = skip(text, i)
        if j != i:
            i = j
            continue
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return None


def definitions(text):
    """(name, text) of each executable definition of a submitted text."""
    out = []
    for m in FN.finditer(text):
        head = text[: m.start()].rstrip()
        if re.search(r"\b(spec|proof)$", head):
            continue
        # The attributes directly above.
        start = m.start()
        lines = text[:start].split("\n")[:-1]
        while lines and lines[-1].strip().startswith("#["):
            start -= len(lines.pop()) + 1
        # The body is the last brace group before the next item.
        i, end = m.end(), None
        while i < len(text):
            j = skip(text, i)
            if j != i:
                i = j
                continue
            if text[i] == ";" and end is None:
                break
            if text[i] == "{":
                end = group_end(text, i)
                if end is None:
                    break
                rest = text[end:].lstrip()
                if not rest or ITEM.match(rest):
                    break
                i = end
                continue
            i += 1
        if end is not None:
            out.append((m.group(1), text[start:end]))
    return out


def unit_at(text, name_pos):
    mods = [m.group(1) for m in MOD.finditer(text[:name_pos])]
    return mods[-1] if mods else None


def submitted(call):
    """(path, text) of the executable definitions a writing call holds."""
    a = call.get("args") or {}
    if call["name"] in ("tx_put", "write"):
        code, unit = a.get("code"), a.get("unit")
        if not isinstance(code, str) or not isinstance(unit, str):
            return []
        return [(f"{unit}::{n}", t) for n, t in definitions(code)]
    path, content = a.get("path"), a.get("content")
    if not isinstance(path, str) or not path.endswith(".bmb") or not isinstance(content, str):
        return []
    out = []
    for n, t in definitions(content):
        unit = unit_at(content, content.find(t))
        if unit:
            out.append((f"{unit}::{n}", t))
    return out


def rows_of(text):
    """def -> status, of the definition rows in a result's text."""
    out = {}
    for line in (text or "").splitlines():
        if line.startswith('{"def":'):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r.get("status"), str):
                out[r["def"]] = r["status"]
    return out


def session(calls):
    """One row per first submission of a path: def, lines, bytes, ensures,
    verdict (`pass`, `fail`, `rewritten`, `rejected`, `none`)."""
    seen, out = set(), []
    for k, call in enumerate(calls):
        if call["name"] not in WRITES:
            continue
        for path, text in submitted(call):
            if path in seen:
                continue
            seen.add(path)
            verdict = "none"
            for later in [call] * (call["name"] == "write") + calls[k + 1:]:
                if later is not call and later["name"] in WRITES and any(p == path for p, _ in submitted(later)):
                    verdict = "rewritten"
                    break
                if later["name"] not in JUDGES:
                    continue
                status = rows_of(later.get("text")).get(path)
                if status in ("verified", "failed"):
                    verdict = "pass" if status == "verified" else "fail"
                    break
                if later.get("error") and (later["name"] != "write" or later is call):
                    verdict = "rejected"
                    break
            out.append({"def": path, "lines": text.count("\n") + 1, "bytes": len(text.encode()),
                        "ensures": bool(re.search(r"\bensures\b", text)), "verdict": verdict})
    return out


def runs(bench):
    for d in sorted(bench.rglob("*.sessions")):
        rel = d.relative_to(bench)
        name = d.name[: -len(".sessions")]
        if rel.parts[0] == "bnb" or name.endswith(("-rust", "-verus")):
            continue
        yield rel, d


def count(bench):
    rows, totals = [], collections.Counter()
    for rel, d in runs(bench):
        for f in sorted(d.glob("*.json.gz")):
            with gzip.open(f) as h:
                s = json.load(h)
            calls = s.get("calls") or []
            totals["sessions"] += 1
            subs = session(calls)
            if not subs:
                totals["sessions with edit_ast only" if any(c["name"] == "edit_ast" for c in calls) else "sessions with no submission"] += 1
            for r in subs:
                rows.append(dict(r, bench=rel.parts[0], run=str(rel), task=s.get("id"), model=s.get("agent")))
    return rows, totals


def cuts(values):
    """The 20th, 40th, 60th and 80th percentile values (nearest rank)."""
    v = sorted(values)
    return [v[min(len(v) - 1, (len(v) * q + 4) // 5 - 1)] for q in (1, 2, 3, 4)] if v else []


def table(rows):
    judged = [r for r in rows if r["verdict"] in ("pass", "fail")]
    cs = cuts([r["lines"] for r in judged])
    parts = [[] for _ in range(5)]
    for r in judged:
        parts[sum(r["lines"] > c for c in cs)].append(r)
    return {
        "submissions": len(rows), "judged": len(judged),
        "no_verdict": dict(collections.Counter(r["verdict"] for r in rows if r not in judged)),
        "cuts": cs,
        "parts": [{"n": len(p), "passed": sum(r["verdict"] == "pass" for r in p),
                   "lines": [min(r["lines"] for r in p), max(r["lines"] for r in p)] if p else None} for p in parts],
    }


def report(rows, totals=None):
    out = {"totals": dict(totals or {}), "all": table(rows), "by_model": {}, "by_ensures": {}, "by_bench": {}}
    for m in sorted({r["model"] or "" for r in rows}):
        out["by_model"][m] = table([r for r in rows if (r["model"] or "") == m])
    for e in (True, False):
        out["by_ensures"]["with" if e else "without"] = table([r for r in rows if r["ensures"] == e])
    for b in sorted({r["bench"] for r in rows}):
        t = table([r for r in rows if r["bench"] == b])
        out["by_bench"][b] = {"submissions": t["submissions"], "judged": t["judged"]}
    return out


def main(argv):
    if len(argv) == 4 and argv[1] == "count":
        rows, totals = count(Path(argv[2]))
        with open(argv[3], "w", encoding="utf-8") as h:
            for r in rows:
                h.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        print(json.dumps(report(rows, totals), indent=1))
        return 0
    if len(argv) == 3 and argv[1] == "report":
        with open(argv[2], encoding="utf-8") as h:
            print(json.dumps(report([json.loads(l) for l in h]), indent=1))
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
