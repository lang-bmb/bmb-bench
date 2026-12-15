#!/usr/bin/env python3
"""Self-check of vocab.py: the verdict of a pair, the pairing, the report on
made rows, and (with LANG_BMB) one lemma through the gate: a predicate of the
standard library against itself is proved the same, against its negation is
different."""
import os
import sys
from pathlib import Path

import fits
import vocab


def rules():
    assert vocab.judge({"status": "verified", "counterexample": False, "confirmed": False}) == "same"
    assert vocab.judge({"status": "failed", "counterexample": True, "confirmed": True}) == "different"
    # A counterexample that leaves something unknown decides nothing.
    assert vocab.judge({"status": "failed", "counterexample": True, "confirmed": False}) == "undecided"
    assert vocab.judge({"status": "rejected", "counterexample": False, "confirmed": False}) == "undecided"
    p = lambda path, sig: {"path": path, "sig": sig}
    preds = {"a": [p("a::f", ("", ("u8",), "bool")), p("a::g", ("", ("u8",), "bool"))],
             "b": [p("b::h", ("", ("u8",), "bool")), p("b::k", ("", ("u8", "u8"), "bool"))]}
    pairs, within = vocab.pairs_of(preds)
    assert within == 1 and sorted((f["path"], g["path"]) for (_, f), (_, g) in pairs) == [("a::f", "b::h"), ("a::g", "b::h")]
    assert vocab.closure({"x": {"y"}, "y": {"x", "z"}}, ["x"]) == {"x", "y", "z"}
    result = {"lang_bmb": "0" * 40, "bmb_packages": "1" * 40, "cpu_s": 0.0, "pairs_within_a_program": 1,
              "predicates": {"hex": [{"path": "hex::f", "recursive": False, "k1": []}, {"path": "hex::g", "recursive": True, "k1": ["std"]}],
                             "std": [{"path": "std::u::h", "recursive": False, "k1": ["hex"]}, {"path": "std::u::k", "recursive": False, "k1": []}]},
              "pairs": [{"a": "hex::f", "in_a": "hex", "b": "std::u::k", "in_b": "std", "recursive": False, "verdict": "same", "status": "verified"},
                        {"a": "hex::g", "in_a": "hex", "b": "std::u::k", "in_b": "std", "recursive": True, "verdict": "undecided", "status": "failed"}],
              "names_before": {"hex": [["hex::f", "std::u::h", "std"]]}, "fns": {"hex": 4}}
    per, _ = vocab.tables(result)
    assert per["hex"] == {"predicates": 2, "recursive": 1, "k1": 1, "k3": 1, "mate": 2, "undecided_only": 0}, per["hex"]
    assert per["std"]["mate"] == 2
    text = vocab.report(result)
    assert "4/4 (100.0%)" in text and "Not measured" in text, text  # one of two pairs decided: under 70%
    assert "| `hex` | 2 | 4 | 0.50 | 1 | 1 | 2 |" in text, text


def gate():
    root = Path(os.environ["LANG_BMB"])
    exe = os.environ.get("BMB", str(root / "target/release/bmb"))
    prog = fits.Program(exe, [root / "lib/std/bytes.bmb"])
    f = {"call": "digit", "params": [("c", "u8")]}
    same = vocab.lemma(0, f, f, ["digit"])
    other = vocab.lemma(1, f, {"call": "!digit"}, ["digit"])
    a = fits.run_probes(prog, [{"unit": "bytes", "extra": "", "text": same}, {"unit": "bytes", "extra": "", "text": other}])
    assert [vocab.judge(x) for x in a] == ["same", "different"], a


if __name__ == "__main__":
    rules()
    if "LANG_BMB" in os.environ:
        gate()
    elif "--rules" not in sys.argv:
        sys.exit("test_vocab: LANG_BMB is not set (or pass --rules for the rules alone)")
    print("ok")
