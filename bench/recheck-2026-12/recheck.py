#!/usr/bin/env python3
"""Recomputes, from the committed rows alone, the figures of README.md in
this directory: the planted-defect counts of BCB by what caught them, the
cumulative CPU of BCB and of the trunk replay by component, the BMB/Rust
ratios with and without Rust's product build and under each Rust test
selection, how arms T and F decided the trunk histories, and the pair set by
family. Standard library only; no command of a toolchain is run.

  python3 bench/recheck-2026-12/recheck.py            # every section, Markdown on stdout
  python3 bench/recheck-2026-12/recheck.py --check    # also compare with tables.md beside this file

The pair-by-pair table of the earlier replay of the pair set is not in this
repository: it is in lang-bmb's history (`dev-docs/experiments/commute/
results.md` at commit faab1b8e). earlier-pairs.json beside this file is a
copy of its columns k, family, parameters and "merge proves", written by

  LANG_BMB=/path/to/lang-bmb python3 bench/recheck-2026-12/recheck.py --extract

With $LANG_BMB set, every run compares the copy with that source.
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
BCB = os.path.join(BENCH, "bcb", "results", "2a14e", "rows")
TRUNK = os.path.join(BENCH, "trunk", "results")
EARLIER = ("faab1b8e", "dev-docs/experiments/commute/results.md")
EARLIER_COPY = os.path.join(HERE, "earlier-pairs.json")

BCB_HISTORIES = ("body-only-1k", "body-heavy-1k", "contract-heavy-1k", "body-heavy-1k-depth2",
                 "body-heavy-1k-depth6", "body-only-10k", "body-heavy-10k", "contract-heavy-10k")
DEFECTS = ("body-heavy-1k", "contract-heavy-1k", "body-only-1k")


def load(path):
    """(header lines, rows) of a JSONL result file."""
    heads, rows = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            (heads if r.get("header") else rows).append(r)
    return heads, rows


def table(head, rows, text=1):
    """A Markdown table; the first `text` columns are text, the rest numbers."""
    out = ["| " + " | ".join(head) + " |",
           "| " + " | ".join("---" if i < text else "---:" for i in range(len(head))) + " |"]
    return out + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows] + [""]


def s(x):
    return f"{x:,.1f}"


# ------------------------------------------------------------------ BCB defects

def defects():
    """S1, S2: what caught each planted defect (bcb.py `defects`: `proof` is
    the failed proof gate, `B1_tests` the output comparison of the selected
    remaining tests, R0/R1/R2 a failing selected Rust test)."""
    keys = ("planted", "proof", "B1 output only", "B1", "B0", "R0", "R1", "R2",
            "B1 not R0", "of them output only", "of them proof", "B1 not R2", "R0 not R2",
            "R2 not B1", "R0 not B1", "R0 not proof")
    total, rows = collections.Counter(), []
    for name in DEFECTS:
        c = collections.Counter()
        for r in load(os.path.join(BCB, name + ".defects.jsonl"))[1]:
            if "def" not in r:
                c["skipped"] += 1
                continue
            assert r["B1"] == (r["proof"] or r["B1_tests"]), r
            c["planted"] += 1
            for a in ("proof", "B1", "B0", "R0", "R1", "R2"):
                c[a] += r[a]
            c["B1 output only"] += (not r["proof"]) and r["B1_tests"]
            miss = r["B1"] and not r["R0"]
            c["B1 not R0"] += miss
            c["of them output only"] += miss and not r["proof"]
            c["of them proof"] += miss and r["proof"]
            c["B1 not R2"] += r["B1"] and not r["R2"]
            c["R0 not R2"] += r["R0"] and not r["R2"]
            c["R2 not B1"] += r["R2"] and not r["B1"]
            c["R0 not B1"] += r["R0"] and not r["B1"]
            c["R0 not proof"] += r["R0"] and not r["proof"]
        rows.append([f"`{name}`"] + [c[k] for k in keys])
        total.update(c)
    rows.append(["**all**"] + [total[k] for k in keys])
    return ["## BCB: planted defects by what caught them (N = 1,000)", "",
            "Columns are counts of planted defects. `proof`: the proof gate failed. `B1 output only`: the proof "
            "passed and the output of a selected remaining test differed from the plan's value. "
            "`B1` = `proof` + `B1 output only`.", ""] + table(["History"] + list(keys), rows)


# -------------------------------------------------------------------- BCB costs

def bcb_parts(name):
    """Summed CPU by component: {(arm, cold): {...}} for one history."""
    out = {}
    rust = load(os.path.join(BCB, name + ".rust.jsonl"))[1]
    b1 = load(os.path.join(BCB, name + ".b1.jsonl"))[1]
    for cold in (False, True):
        rr = [r for r in rust if r["cold"] == cold]
        bb = [r for r in b1 if r["cold"] == cold]
        assert len({r["k"] for r in rr}) == len(rr) and len({r["k"] for r in bb}) == len(bb), name
        out[cold] = {"rows": (len(rr), len(bb)),
                     "build": sum(r["build"]["cpu"] for r in rr),
                     "test_build": sum(r["test_build"]["cpu"] for r in rr),
                     **{a: sum(r[a]["cpu"] for r in rr) for a in ("R0", "R1", "R2")},
                     "b1_build": sum(r["build"]["cpu"] for r in bb),
                     "b1_tests": sum(r["tests"]["cpu"] for r in bb)}
    # The four toolchain events: the cold measurement replaces the warm one
    # of the same commit (bcb.py `cumulative`).
    ev = {}
    for arm_rows, fields in ((rust, ("build", "test_build", "R0", "R1", "R2")), (b1, ("build", "tests"))):
        warm = {r["k"]: r for r in arm_rows if not r["cold"]}
        for r in arm_rows:
            if r["cold"]:
                for f in fields:
                    key = f if arm_rows is rust else "b1_" + f
                    ev[key] = ev.get(key, 0.0) + r[f]["cpu"] - warm[r["k"]][f]["cpu"]
    out["extra4"] = ev
    return out


def bcb_costs():
    lines = ["## BCB: cumulative CPU by component (seconds, user + sys; warm rows, 0 events)", "",
             "Rust (one replay serves R0, R1, R2): `cargo build` (the product), `cargo test --no-run` (the test "
             "build), then the test executable under each selection. B1: one command, `bmb build --cache` (proof "
             "gate and executable of the remaining tests together; the rows do not hold them apart), then that "
             "executable.", ""]
    comp, ratio, ev4 = [], [], []
    for name in BCB_HISTORIES:
        p = bcb_parts(name)
        w = p[False]
        c = {a: w["build"] + w["test_build"] + w[a] for a in ("R0", "R1", "R2")}
        b = w["b1_build"] + w["b1_tests"]
        comp.append([f"`{name}`", s(w["build"]), s(w["test_build"]), s(w["R0"]), s(w["R1"]), s(w["R2"]),
                     s(c["R0"]), s(c["R1"]), s(c["R2"]), s(w["b1_build"]), s(w["b1_tests"]), s(b)])
        ratio.append([f"`{name}`"] + [f"{b / c[a]:.3f}" for a in ("R0", "R1", "R2")]
                     + [f"{b / (c[a] - w['build']):.3f}" for a in ("R0", "R1", "R2")]
                     + [f"{100 * w[a] / c[a]:.2f}%" for a in ("R0", "R1", "R2")]
                     + [f"{100 * w['build'] / c['R1']:.1f}%", f"{100 * w['test_build'] / c['R1']:.1f}%"])
        x = p["extra4"]
        c4 = {a: c[a] + x["build"] + x["test_build"] + x[a] for a in ("R0", "R1", "R2")}
        b4 = b + x["b1_build"] + x["b1_tests"]
        ev4.append([f"`{name}`", s(c4["R1"]), s(c4["R2"]), s(b4), f"{b4 / c4['R1']:.3f}", f"{b4 / c4['R2']:.3f}",
                    f"{b4 / (c4['R1'] - w['build'] - x['build']):.3f}",
                    f"{b4 / (c4['R2'] - w['build'] - x['build']):.3f}"])
    lines += table(["History", "Rust product build", "Rust test build", "run R0", "run R1", "run R2",
                    "C_R0", "C_R1", "C_R2", "B1 proof + build", "B1 run", "C_B1"], comp)
    lines += ["Ratios C_B1 / C_Rust. \"No product build\": Rust's `cargo build` taken out of C_Rust (B1 has no "
              "separate product build to take out). Shares are of C_R0, C_R1, C_R2 (test run) and of C_R1 "
              "(builds).", ""]
    lines += table(["History", "B1/R0", "B1/R1", "B1/R2", "B1/R0, no product build", "B1/R1, no product build",
                    "B1/R2, no product build", "R0 run share", "R1 run share", "R2 run share",
                    "product build share of C_R1", "test build share of C_R1"], ratio)
    lines += ["With the four toolchain events (the cold measurement in place of the warm one at the four event "
              "commits):", ""]
    lines += table(["History", "C_R1", "C_R2", "C_B1", "B1/R1", "B1/R2", "B1/R1, no product build",
                    "B1/R2, no product build"], ev4)
    return lines


# ------------------------------------------------------------------------ trunk

def cell_files(d):
    files = glob.glob(os.path.join(TRUNK, d, "*-w*.jsonl"))
    return sorted(files, key=lambda p: (os.path.basename(p).split("-1k-w")[0], int(p.rsplit("-w", 1)[1].split(".")[0])))


def trunk_cell(path):
    """{arm: {kind: cpu, "_cpu": total}}, {arm: {k: row}} of one cell (warm-up row left out)."""
    parts, rows = {}, {}
    for r in load(path)[1]:
        if r["status"] == "initial":
            continue
        a = parts.setdefault(r["arm"], collections.Counter())
        for kind, (_, cpu, _) in r["cost"].items():
            a[kind] += cpu
        a["_cpu"] += r["cpu"]
        assert r["k"] not in rows.setdefault(r["arm"], {}), (path, r["arm"], r["k"])
        rows[r["arm"]][r["k"]] = r
    return parts, rows


def trunk_costs():
    lines = ["## Trunk replay: cumulative CPU by component (seconds; N = 1,000, 1,000 commits per cell)", "",
             "T: `reads` + `weaken` + `reprove` (the verdict), `seed` (the commit's own proof into the cache), "
             "`build` (the B1 command on the accepted head). F, FQ: `gate` (the B1 command: proof and executable "
             "in one) and the remaining tests. G, Q: `git merge-file`, `cargo build` (product), `cargo test "
             "--no-run` (test build), the selected tests.", ""]
    for d in ("registered-1", "supplementary-1"):
        comp, ratio = [], []
        for path in cell_files(d):
            parts, _ = trunk_cell(path)
            cell = os.path.basename(path)[:-len(".jsonl")]
            for arm in ("T", "F", "FQ", "G", "Q"):
                if arm not in parts:
                    continue
                p = parts[arm]
                if arm == "T":
                    kinds = [("verdict", p["reads"] + p["weaken_reader"] + p["reprove_world"]), ("seed proof", p["seed"]),
                             ("build", p["build"])]
                elif arm in ("F", "FQ"):
                    kinds = [("proof + build", p["gate"]), ("test run", p["tests"])]
                else:
                    kinds = [("merge", p["merge"]), ("product build", p["build"]), ("test build", p["test_build"]),
                             ("test run", p["tests"])]
                assert abs(sum(v for _, v in kinds) - p["_cpu"]) < 0.5, (cell, arm)
                comp.append([f"`{cell}`", arm, "; ".join(f"{k} {s(v)}" for k, v in kinds), s(p["_cpu"])])
            bmb = min((a for a in ("T", "F", "FQ") if a in parts), key=lambda a: parts[a]["_cpu"])
            rust = min(("G", "Q"), key=lambda a: parts[a]["_cpu"])
            b, r, f, g = parts[bmb], parts[rust], parts["F"], parts["G"]
            ratio.append([f"`{cell}`", f"{bmb}/{rust}", f"{b['_cpu'] / r['_cpu']:.3f}",
                          f"{b['_cpu'] / (r['_cpu'] - r['build']):.3f}", f"{f['_cpu'] / g['_cpu']:.3f}",
                          f"{f['_cpu'] / (g['_cpu'] - g['build']):.3f}", f"{100 * g['tests'] / g['_cpu']:.2f}%",
                          f"{100 * g['build'] / g['_cpu']:.1f}%", f"{100 * g['test_build'] / g['_cpu']:.1f}%"])
        lines += [f"### `{d}`", ""] + table(["Cell", "Arm", "Components", "Total"], comp, 3)
        lines += table(["Cell", "Cheapest arms", "C_BMB/C_Rust", "no product build", "C_F/C_G",
                        "C_F/C_G, no product build", "G test run share", "G product build share",
                        "G test build share"], ratio, 2)
    return lines


def trunk_decisions():
    """S7: how T and F decided each commit, and whether any offered commit's
    definition-level merge failed the truth check."""
    lines = ["## Trunk replay: decisions of T and F over the ten registered cells", ""]
    out = []
    tot = collections.Counter()
    for path in cell_files("registered-1"):
        _, rows = trunk_cell(path)
        t, f = rows["T"], rows["F"]
        assert set(t) == set(f)

        def decision(r):
            return r["status"], r.get("reason") if r["status"] != "accepted" else None

        differ = sum(1 for k in t if decision(t[k]) != decision(f[k]))
        c = collections.Counter()
        for r in t.values():
            c["T " + (r.get("how") if r["status"] == "accepted" else f"{r['status']} {r['reason']}")] += 1
        for r in f.values():
            c["F " + ("accepted" if r["status"] == "accepted" else f"{r['status']} {r['reason']}")] += 1
        for arm in ("T", "F", "FQ", "G", "Q"):
            # A commit that was offered, has a definition-level merge and whose merged tree fails the truth check.
            c["failing merges offered"] += sum(1 for r in rows[arm].values() if r.get("merge") and r.get("truth_merge") is False)
            c["integration failures"] += sum(1 for r in rows[arm].values() if r["status"] == "accepted" and r.get("truth") is not True)
        for arm in ("G", "Q"):
            c["Rust tests-failed or build-failed"] += sum(1 for r in rows[arm].values() if r.get("reason") in ("tests-failed", "build-failed"))
        c["commits where T and F differ"] = differ
        tot.update(c)
        out.append((os.path.basename(path)[:-len(".jsonl")], c))
    keys = ["commits where T and F differ", "T independent", "T reproved", "T sent-back write-overlap",
            "T sent-back reproof-failed", "T orphaned does-not-apply", "T orphaned no-effect", "T orphaned does-not-prove",
            "F accepted", "F sent-back write-overlap", "F sent-back gate-failed", "F sent-back tests-failed",
            "F orphaned does-not-apply", "F orphaned no-effect", "F orphaned does-not-prove",
            "failing merges offered", "integration failures", "Rust tests-failed or build-failed"]
    other = sorted(set(tot) - set(keys))
    assert not other, other
    lines += table(["Cell"] + keys, [[f"`{n}`"] + [c[k] for k in keys] for n, c in out]
                   + [["**all**"] + [tot[k] for k in keys]])
    lines += ["`failing merges offered`: over all five arms, rows of a commit that has a definition-level merge on "
              "that arm's trunk and whose merged tree fails the truth check. `integration failures`: accepted "
              "rows whose tree fails it, all five arms.", ""]
    return lines


# ------------------------------------------------------------------------ pairs

def extract_earlier():
    """{k: [family, params, merge proves]} of the earlier replay's table, read
    from lang-bmb's history; None without $LANG_BMB."""
    d = os.environ.get("LANG_BMB")
    if not d:
        return None
    r = subprocess.run(["git", "show", f"{EARLIER[0]}:{EARLIER[1]}"], cwd=d, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"recheck: {d} does not have {EARLIER[0]}:{EARLIER[1]}")
    text = r.stdout.split("## 의미 충돌 집합(T1-19)")[1].split("\n## ")[0]
    out = {}
    for m in re.finditer(r"^\| (\d+) \| `(\w+)` \| `(\{.*?\})` \| (True|False) \|", text, re.M):
        out[int(m.group(1))] = [m.group(2), json.loads(m.group(3)), m.group(4) == "True"]
    return out


def earlier_pairs():
    """The earlier replay's table as copied to earlier-pairs.json beside this
    file (`--extract` writes it). With $LANG_BMB the copy is compared with
    the source."""
    with open(EARLIER_COPY, encoding="utf-8") as f:
        copy = {int(k): v for k, v in json.load(f)["pairs"].items()}
    source = extract_earlier()
    if source is not None and source != copy:
        sys.exit("recheck: earlier-pairs.json differs from the table in lang-bmb's history")
    return copy


def pair_files():
    files = [("registered-1/pairs.jsonl", os.path.join(TRUNK, "registered-1", "pairs.jsonl"))]
    for p in sorted(glob.glob(os.path.join(TRUNK, "supplementary-2", "**", "*.jsonl"), recursive=True)):
        files.append((os.path.relpath(p, TRUNK), p))
    return files


def pairs():
    lines = ["## Pair set: merges that fail the truth check, by family", "",
             "Per file: the pairs whose definition-level merge fails the truth check, and how many of those each "
             "arm let in. The header fields name the compiler and the truth check.", ""]
    old = earlier_pairs()
    truths, decided, fams = {}, {}, None
    head_rows, let = [], []
    for label, path in pair_files():
        heads, rows = load(path)
        h, m = heads[0], heads[0]["machine"]
        by_k = {}
        for r in rows:
            by_k.setdefault(r["k"], {})[r["arm"]] = r
        fam = {k: next(iter(v.values()))["family"] for k, v in by_k.items()}
        fams = fams or sorted(set(fam.values()))
        fail = {k: next(iter(v.values()))["truth_merge"] is not True for k, v in by_k.items()}
        assert all(len({r["truth_merge"] for r in v.values()}) == 1 for v in by_k.values()), label
        truths[label] = fail
        decided[label] = {(arm, k): r["status"] for k, v in by_k.items() for arm, r in v.items() if arm != "truth"}
        head_rows.append([f"`{label}`", str(m.get("lang_bmb_commit"))[:8], str(m.get("bmb_sha"))[:8], h["truth"],
                          str(m.get("history_sha"))[:8], len(by_k), sum(fail.values()),
                          sum(1 for k in by_k if fail[k] == old[k][2])]
                         + [sum(1 for k in by_k if fail[k] and fam[k] == f) for f in fams])
        for arm in ("T", "F", "G"):
            rs = [v[arm] for v in by_k.values() if arm in v]
            if rs:
                let.append([f"`{label}`", arm, sum(1 for r in rs if r["status"] == "accepted"),
                            sum(1 for r in rs if r["status"] == "sent-back"),
                            sum(1 for r in rs if r["truth_merge"] is not True),
                            sum(1 for r in rs if r["status"] == "accepted" and r.get("truth") is not True),
                            sum(1 for r in rs if r["status"] == "sent-back" and r["truth_merge"] is True),
                            s(sum(r["cpu"] for r in rs))])
    fam = {k: v[0] for k, v in old.items()}
    head_rows.insert(0, [f"earlier replay (lang-bmb `{EARLIER[0]}`, `{EARLIER[1]}`)", EARLIER[0], "", "whole proof",
                         "46068666 (its `MANIFEST`)", len(old), sum(not v[2] for v in old.values()), 0]
                     + [sum(1 for k, v in old.items() if not v[2] and v[0] == f) for f in fams])
    lines += table(["Rows", "Compiler (lang-bmb)", "Binary", "Truth", "Pair set SHA-256", "Pairs", "Failing merges",
                    "Merge verdicts that differ from the earlier replay's"]
                   + [f"`{f}`" for f in fams], head_rows, 5)
    lines += table(["Rows", "Arm", "Accepted", "Sent back", "Failing merges", "Failing merges let in",
                    "Sent back although the merge proves", "CPU (s)"], let, 2)
    # The earlier table names each pair's family and drawn parameters; the truth rows of today's set carry them too.
    for label, path in pair_files():
        rows = [r for r in load(path)[1] if "params" in r]
        if rows:
            same_set = sum(1 for r in rows if old[r["k"]][:2] == [r["family"], r["params"]])
            lines += [f"Pairs of `{label}` whose family and parameters are those of the earlier table: {same_set} of "
                      f"{len(rows)}.", ""]
            break
    reg = truths["registered-1/pairs.jsonl"]
    diff = sorted(k for k in old if (not old[k][2]) != reg[k])
    lines += [f"Pairs whose merge verdict differs between the earlier replay and `registered-1/pairs.jsonl`: "
              f"{len(diff)} (failing then, proving now: {sum(1 for k in diff if not old[k][2])}; the reverse: "
              f"{sum(1 for k in diff if old[k][2])}).", ""]
    lines += table(["k", "Family", "Parameters", "Earlier", "Registered"],
                   [[k, f"`{old[k][0]}`", f"`{json.dumps(old[k][1], sort_keys=True)}`",
                     "proves" if old[k][2] else "fails", "fails" if reg[k] else "proves"] for k in diff], 5)
    labels = list(truths)
    same = []
    for a in labels[:1]:
        for b in labels[1:]:
            both = set(decided[a]) & set(decided[b])
            same.append([f"`{a}`", f"`{b}`", sum(1 for k in truths[a] if k in truths[b] and truths[a][k] != truths[b][k]),
                         "/".join(sorted({arm for arm, _ in both}, key="TFG".find)) or "none",
                         sum(1 for x in both if decided[a][x] != decided[b][x]) if both else ""])
    if same:
        lines += table(["Rows", "Against", "Pairs whose merge verdict differs", "Arms in both",
                        "Decisions of those arms that differ"], same, 2)
    return lines


def report():
    lines = ["# Recomputed from the committed rows", "",
             "Output of `python3 bench/recheck-2026-12/recheck.py`. Rows: "
             "`bench/bcb/results/2a14e/rows/`, `bench/trunk/results/`.", ""]
    for part in (defects, bcb_costs, trunk_costs, trunk_decisions, pairs):
        lines += part()
    return "\n".join(lines).rstrip("\n") + "\n"


def main():
    if "--extract" in sys.argv[1:]:
        pairs_ = extract_earlier()
        if pairs_ is None:
            sys.exit("recheck: --extract needs $LANG_BMB")
        with open(EARLIER_COPY, "w", encoding="utf-8") as f:
            src = {"repository": "lang-bmb", "commit": EARLIER[0], "path": EARLIER[1],
                   "columns": ["family", "parameters", "merge proves"]}
            f.write('{"source": ' + json.dumps(src) + ',\n "pairs": {\n')
            f.write(",\n".join(f'  "{k}": {json.dumps(v, sort_keys=True)}' for k, v in sorted(pairs_.items())))
            f.write("\n }}\n")
        print(f"recheck: {len(pairs_)} pairs written to earlier-pairs.json")
        return
    text = report()
    if "--check" in sys.argv[1:]:
        with open(os.path.join(HERE, "tables.md"), encoding="utf-8") as f:
            if f.read() != text:
                sys.exit("recheck: the output differs from tables.md")
        print("recheck: tables.md is what the rows give")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
