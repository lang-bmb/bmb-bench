#!/usr/bin/env python3
"""Self-check of fits.py: the verdict rules on made answers, and the three
stages on one unit of the standard library (LANG_BMB/lib/std/bytes.bmb, with
the compiler BMB or LANG_BMB/target/release/bmb)."""
import os
import sys
from pathlib import Path

import fits

ok = {"status": "verified", "counterexample": False}
cex = {"status": "failed", "counterexample": True}
dunno = {"status": "failed", "counterexample": False}
bad = {"status": "rejected", "counterexample": False}


def rules():
    assert fits.verdict(True, ok, cex) == ("fits", "as written")
    assert fits.verdict(True, cex, ok) == ("fits", "unfolded")
    assert fits.verdict(True, cex, dunno) == ("undecided", None)
    assert fits.verdict(True, dunno, cex) == ("misses", None)
    assert fits.verdict(True, cex, bad) == ("misses", None)
    assert fits.verdict(True, bad, bad) == ("rejected", None)
    # A candidate that is not proved never fits, whatever its probes say.
    assert fits.verdict(False, ok, ok) == ("unproved", None)
    assert fits.best([cex, ok, bad]) is ok and fits.best([bad, cex, dunno]) is dunno
    assert fits.effects("pure") == frozenset() and fits.effects("alloc, io") == {"alloc", "io"}
    req = {"params": [("r", "Option<u8>"), ("s", "&[u8]"), ("n", "usize")]}
    assert fits.added_requires(req) == "s.len() <= 100"
    assert fits.added_requires({"params": [("x", "Foo")]}) is None


def stages():
    root = Path(os.environ["LANG_BMB"])
    exe = os.environ.get("BMB", str(root / "target/release/bmb"))
    prog = fits.Program(exe, [root / "lib/std/bytes.bmb"])
    row = prog.by_path["bytes::parse_u64"]
    assert row in fits.eligible(prog)
    qs = fits.questions(prog, row)
    assert {q["cond"] for q in qs} >= {"b", "d"}, qs
    base = fits.requirement(prog, row)
    wrong = dict(base, ensures=base["ensures"] + ["false"])
    answers, probes = fits.ask(prog, [base, wrong] + [q["req"] for q in qs])
    own = lambda a: next(x for x in a if x["def"] == "bytes::parse_u64")
    assert own(answers[0])["verdict"] == "fits"
    assert own(answers[1])["verdict"] != "fits", answers[1]
    for q, a in zip(qs, answers[2:]):
        assert own(a)["verdict"] == "fits", (q["what"], a)
    assert probes >= 2 * len(answers)
    ms = fits.mutants(prog, row)
    rejected = [m for m in ms if m["mutant"] == "failed"]
    assert rejected and all(m["verdict"] == "unproved" for m in rejected), ms
    assert not any(m["verdict"] == "fits" and m["mutant"] == "failed" for m in ms)
    # The sample: the rows end at the rejected mutant of the lowest site.
    one = fits.mutants(prog, row, sample=True)
    first = min(rejected, key=lambda m: int(m["what"].split()[1].rstrip(":")))
    assert [m["mutant"] for m in one].count("failed") == 1 and one[-1]["what"] == first["what"], (one, first)


if __name__ == "__main__":
    rules()
    if "LANG_BMB" in os.environ:
        stages()
    elif "--rules" not in sys.argv:
        sys.exit("test_fits: LANG_BMB is not set (or pass --rules for the rules alone)")
    print("ok")
