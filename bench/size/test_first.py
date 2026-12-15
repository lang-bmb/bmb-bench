#!/usr/bin/env python3
"""Self-check of first.py on made texts and calls: where a definition ends,
which submissions count, and where the verdict is read."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import first  # noqa: E402

TEXT = '''spec fn le(a: i64, b: i64) -> bool { a <= b }

#[effects(pure)]
#[uses(le)]
fn clamp(x: i64, lo: i64) -> (r: i64)
    requires le(lo, 9),
    ensures if x < lo { r == lo } else { r == x },
{
    let s: &str = "}{";  // } not a brace
    if x < lo { lo } else { x }
}

proof fn lemma() ensures true, { }

pub fn two() -> i64 { 2 }
'''


def call(name, text="", error=False, **args):
    return {"name": name, "args": args, "text": text, "error": error}


def row(d, status):
    return '{"def":"%s","status":"%s","obligations":1,"failed":0}\n' % (d, status)


def main():
    ds = first.definitions(TEXT)
    assert [n for n, _ in ds] == ["clamp", "two"], ds
    assert ds[0][1].startswith("#[effects(pure)]") and ds[0][1].endswith("{ lo } else { x }\n}"), ds[0][1]
    assert ds[0][1].count("\n") + 1 == 9
    assert ds[1][1] == "pub fn two() -> i64 { 2 }"
    assert first.definitions("fn open() -> i64 {") == []
    assert first.submitted(call("write_file", path="src/lib.rs", content=TEXT)) == []
    assert [p for p, _ in first.submitted(call("write_file", path="src/t.bmb", content="mod t {\n" + TEXT + "}\n"))] == ["t::clamp", "t::two"]

    # A commit without rows is passed over; the verify after it gives the verdict.
    calls = [call("tx_put", '{"tx":1,"ops":1}', code=TEXT, unit="u", tx=1),
             call("tx_commit", '{"committed":true,"changed":["u::clamp"],"removed":[]}', tx=1),
             call("verify", row("u::clamp", "failed") + row("u::two", "verified")),
             call("tx_put", "", code="fn two() -> i64 { 3 }", unit="u", tx=2),
             call("verify", row("u::two", "failed"))]
    got = {r["def"]: r for r in first.session(calls)}
    assert got["u::clamp"]["verdict"] == "fail" and got["u::clamp"]["ensures"] and got["u::clamp"]["lines"] == 9
    assert got["u::two"]["verdict"] == "pass" and not got["u::two"]["ensures"]  # the second writing is not counted
    assert len(got) == 2

    # Rejected, written again, and a write that commits at once.
    calls = [call("tx_put", "", code="fn a() -> i64 { 1 }\nfn b() -> i64 { 1 }", unit="u"),
             call("tx_put", "", code="fn b() -> i64 { 2 }", unit="u"),
             call("tx_commit", '{"code":"E0103","severity":"error"}', error=True),
             call("write", '{"committed":true}\n' + row("u::c", "verified"), code="fn c() -> i64 { 1 }", unit="u"),
             call("write_file", "wrote", path="src/v.bmb", content="mod v {\n    fn d() -> i64 { 1 }\n}\n")]
    got = {r["def"]: r["verdict"] for r in first.session(calls)}
    assert got == {"u::a": "rejected", "u::b": "rewritten", "u::c": "pass", "v::d": "none"}, got

    assert first.cuts(list(range(1, 11))) == [2, 4, 6, 8]
    rows = [{"lines": n, "verdict": "pass" if n < 6 else "fail", "model": "m", "ensures": True, "bench": "x"} for n in range(1, 11)]
    t = first.table(rows + [dict(rows[0], verdict="none")])
    assert t["judged"] == 10 and t["no_verdict"] == {"none": 1}
    assert [p["n"] for p in t["parts"]] == [2, 2, 2, 2, 2] and [p["passed"] for p in t["parts"]] == [2, 2, 1, 0, 0]
    print("first: ok")


if __name__ == "__main__":
    main()
