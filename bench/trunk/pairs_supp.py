#!/usr/bin/env python3
"""The pair set of `trunk.py pairs` with two things that command does not
offer: the truth check without caches, and arm F. Supplementary rows only;
`trunk.py`, `judge.py`, `semantic.py` and `MANIFEST` are not touched, and
the registered arms run through `trunk.pair_rows` as it is.

  pairs_supp.py run --work DIR --out P.jsonl [--arms t,g,f] [--limit N]
           (the same command continues a stopped run)
  pairs_supp.py truth --work DIR --out P.jsonl [--limit N]
           (no arm: the proof without caches of each pair's base, A, B and
            definition-level merge)
  pairs_supp.py families P.jsonl [P2.jsonl ...]
           (per family and arm: accepted, sent back, merges that fail the
            truth check, failing merges let in)

What differs from `trunk.py pairs`:

  truth   `trunk.py pairs` proves the base, A, B, the merge and G's text
          merge through one incremental cache kept over the whole set
          (`--truth cache`). Here each of them is proved by `bmb verify`
          without any cache (`--truth cold` of `trunk.py run`), so a verdict
          cannot come from a cache entry.
  arm F   The whole gate at every merge, on a two-commit trunk: the trunk is
          at A (A entered through the gate, so the arm's kept cache holds
          it) and B's definition-level merge is gated through the same
          cache. The pair set has no tests and no driver, so the gate is the
          proof alone: `bmb verify --cache C --stats S SRC`, the command of
          `trunk.py run --f-gate verify`. A pair whose two sides write one
          definition has no merge (`write-overlap`). The row is B's; the
          gate of A is in `head_gate` and is not part of `cpu`. The cache is
          kept over the whole set, as arm T's is.

Arms T and G are `trunk.pair_rows` unchanged: T's verdict with `judge.py`
through its own kept cache, G the text merge of the BMB files. Only the
object that answers "does this tree prove" is replaced by the cold proof.

Uses $BMB or target/release/bmb, copied to DIR/bin/bmb on the first run.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trunk  # noqa: E402  (puts bench/bcb and bench on the path)
import judge  # noqa: E402
import semantic  # noqa: E402
from trunk import bcb  # noqa: E402

ARMS = ("t", "g", "f")


class Cold:
    """Answers `proves` with a proof without caches; counts its calls."""

    def __init__(self, path):
        self.path, self.calls, self.cpu = path, 0, 0.0

    def proves(self, src):
        code, _, cpu, _ = judge.call([self.path, "verify", src])
        self.calls += 1
        self.cpu += cpu
        return code == 0


def gate(path, cache, src, stats):
    """The proof gate through the kept cache: (passed, definitions encoded
    again, [calls, cpu, wall])."""
    if os.path.exists(stats):
        os.unlink(stats)
    code, _, cpu, wall = judge.call([path, "verify", "--cache", cache, "--stats", stats, src])
    encoded = None
    if os.path.exists(stats):
        encoded = len(json.loads("".join(trunk.read_lines(stats)))["encoded"])
    return code == 0, encoded, [1, round(cpu, 4), round(wall, 4)]


def f_row(pair, bg, d, truth, path, cache):
    """Arm F's row of one pair (B's row). `truth` is the merge's truth check
    (None: no merge, or the pair is invalid)."""
    base, a, b, m = semantic.trees(bg, pair)
    stats = os.path.join(d, "f-stats.json")
    row = {"arm": "F", "k": pair["k"], "family": pair["family"], "window": 1, "merge": m is not None}
    ok_a, _, head_gate = gate(path, cache, a.write(os.path.join(d, "fa")), stats)
    if not ok_a:
        raise RuntimeError(f"pair {pair['k']}: A does not pass the gate although it proves")
    cost = {}
    if m is None:
        row.update({"status": "sent-back", "reason": "write-overlap"})
    else:
        ok, encoded, cost["gate"] = gate(path, cache, m.write(os.path.join(d, "fm")), stats)
        row.update({"status": "accepted", "how": "gate"} if ok else {"status": "sent-back", "reason": "gate-failed"})
        row["encoded"] = encoded
    row.update({"truth": truth, "truth_merge": truth, "cost": cost, "cpu": trunk.total(cost, 1),
                "wall": trunk.total(cost, 2), "head_gate": head_gate})
    return row


def header(mode, args, got, prs, defs):
    args.window, args.f_gate, args.truth = 1, "verify" if "f" in args.arms.split(",") else "none", "cold"
    head = trunk.header_row(mode, semantic.frozen_name(), got, args, defs=defs, pairs=len(prs), limit=args.limit)
    head["driver"] = {"file": "pairs_supp.py", "sha": bcb.sha(os.path.abspath(__file__))}
    return head


def setup(args):
    hdr, prs, got = semantic.frozen()
    if got != semantic.recorded_sha():
        sys.exit("pairs_supp: the generated pair set differs from MANIFEST; refusing to run")
    os.makedirs(args.work, exist_ok=True)
    path = trunk.pin_compiler(args.work)
    return hdr, prs, got, path, semantic.background(hdr["defs"])


def run(args):
    arms = args.arms.split(",")
    if not arms or any(a not in ARMS for a in arms):
        sys.exit(f"pairs_supp: --arms of {','.join(ARMS)}")
    hdr, prs, got, path, bg = setup(args)
    d = os.path.join(args.work, "pairs")
    head = header("pairs", args, got, prs, hdr["defs"])
    done = trunk.resume(args.out, head)
    cold = Cold(path)
    bmb = judge.Bmb(path, os.path.join(d, "t-cache"))
    f_cache = os.path.join(d, "f-cache")
    with open(args.out, "a", encoding="utf-8") as out:
        out.write(json.dumps(head) + "\n")
        for pair in prs[:args.limit]:
            todo = [x.upper() for x in arms if pair["k"] not in done.get(x.upper(), {})]
            if not todo:
                continue
            # T and G as registered; with neither, the rows of a made-up arm G
            # would be wasted work, so the truth is asked directly.
            reg = tuple(x for x in ("T", "G") if x in todo)
            rows = trunk.pair_rows(pair, bg, d, cold, bmb, args.variant, reg) if reg else []
            if "F" in todo:
                if rows:
                    valid, truth = rows[0]["status"] != "skipped", rows[0]["truth_merge"]
                else:
                    valid, truth = pair_truth(pair, bg, d, cold)
                if valid:
                    rows.append(f_row(pair, bg, d, truth, path, f_cache))
                else:
                    rows.append({"arm": "F", "k": pair["k"], "family": pair["family"], "window": 1,
                                 "status": "skipped", "reason": "invalid-pair", "truth": None,
                                 "truth_merge": None, "cost": {}, "cpu": 0.0, "wall": 0.0})
            out.write("".join(json.dumps(r) + "\n" for r in rows))
            out.flush()


def pair_truth(pair, bg, d, cold):
    """(whether base, A and B each prove, the merge's proof or None)."""
    base, a, b, m = semantic.trees(bg, pair)
    valid = all(cold.proves(t.write(os.path.join(d, n))) for n, t in (("o", base), ("a", a), ("b", b)))
    return valid, (cold.proves(m.write(os.path.join(d, "m"))) if m is not None and valid else None)


def truth(args):
    """No arm: one row per pair with the cold proofs of base, A, B and the merge."""
    args.arms, args.variant = "", "world"
    hdr, prs, got, path, bg = setup(args)
    d = os.path.join(args.work, "pairs")
    head = header("pairs-truth", args, got, prs, hdr["defs"])
    head["arms"] = []
    done = trunk.resume(args.out, head)
    cold = Cold(path)
    with open(args.out, "a", encoding="utf-8") as out:
        out.write(json.dumps(head) + "\n")
        for pair in prs[:args.limit]:
            if pair["k"] in done.get("truth", {}):
                continue
            base, a, b, m = semantic.trees(bg, pair)
            row = {"arm": "truth", "k": pair["k"], "family": pair["family"], "params": pair["params"],
                   "merge": m is not None}
            for n, t in (("base", base), ("a", a), ("b", b)):
                row[n] = cold.proves(t.write(os.path.join(d, n)))
            row["truth_merge"] = cold.proves(m.write(os.path.join(d, "m"))) if m is not None else None
            out.write(json.dumps(row) + "\n")
            out.flush()


def families(paths):
    """Per file, family and arm: the counts."""
    lines = []
    for p in paths:
        heads, rows = trunk.read_rows(p)
        m = heads[0]["machine"]
        lines += [f"{p}: compiler {m.get('lang_bmb_commit')}, binary {str(m.get('bmb_sha'))[:8]}, "
                  f"truth {heads[0]['truth']}, pair set {str(m.get('history_sha'))[:8]}", "",
                  "| Family | Arm | Pairs | Accepted | Sent back | Merge fails the truth check | Failing merges let in |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
        by = {}
        for r in rows:
            by.setdefault((r["family"], r["arm"]), []).append(r)
        arms = sorted({a for _, a in by}, key="TFG".find)
        for fam in sorted({f for f, _ in by}) + ["all"]:
            for arm in arms:
                rs = [r for (f, a), v in by.items() for r in v if a == arm and fam in (f, "all")]
                if arm == "truth":
                    acc = sent = let = ""
                else:
                    acc = sum(1 for r in rs if r["status"] == "accepted")
                    sent = sum(1 for r in rs if r["status"] == "sent-back")
                    let = sum(1 for r in rs if r["status"] == "accepted" and r.get("truth") is not True)
                failing = sum(1 for r in rs if r.get("truth_merge") is not True)
                lines.append(f"| {'**all**' if fam == 'all' else '`' + fam + '`'} | {arm} | {len(rs)} | {acc} | "
                             f"{sent} | {failing} | {let} |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--arms", default=",".join(ARMS))
    r.add_argument("--variant", choices=judge.VARIANTS, default="world")
    t = sub.add_parser("truth")
    for x in (r, t):
        x.add_argument("--work", required=True)
        x.add_argument("--out", required=True)
        x.add_argument("--limit", type=int)
    f = sub.add_parser("families")
    f.add_argument("results", nargs="+")
    args = p.parse_args(argv)
    if args.cmd == "run":
        run(args)
    elif args.cmd == "truth":
        truth(args)
    else:
        sys.stdout.write(families(args.results))


if __name__ == "__main__":
    main()
