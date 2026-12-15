#!/usr/bin/env python3
"""Self-check of across.py on small made inputs: the body of a definition in
normal form, the trivial rule, and the counts of the report."""
import across

SRC = """unit u {
    spec fn digit(c: u8) -> bool {
        48 <= c && c <= 57
    }

    #[effects(pure)]
    fn dot(s: &[u8], a: usize) -> (r: Result<usize, E>)
        requires a <= s.len(),
        ensures match r { Ok(e) => e == a + 1, Err(x) => true, },
    {
        let b = s[a];
        if b == b'{' { Ok(a + 1) } else { Err(E::X) }
    }

    proof fn first(v: &[u8])
        ensures tape(v),
    {}

    struct P { a: u8 }
}
""".split("\n")


def main():
    assert across.body_of(SRC, 2).strip() == "48 <= c && c <= 57"
    dot = across.body_of(SRC, 7)
    assert dot.strip().startswith("let b = s[a];") and dot.strip().endswith("else { Err(E::X) }"), dot
    assert across.body_of(SRC, 15) == ""
    assert across.body_of(SRC, 19) is None
    assert across.trivial(across.body_of(SRC, 2), 0)
    assert across.trivial(across.body_of(SRC, 15), 1)
    assert not across.trivial(across.body_of(SRC, 2), 2)
    assert not across.trivial(dot, 0)
    assert not across.trivial(None, 0)

    d = lambda path, i, kind="fn", trivial=False: {"path": path, "id": i, "kind": kind, "trivial": trivial}
    programs = {
        "port": [d("p::a", "1"), d("p::b", "1"), d("p::c", "2")],
        "std": [d("s::a", "2", trivial=True), d("s::b", "3", "spec fn"), d("s::c", "4")],
        "x": [d("x::a", "3", "spec fn"), d("x::b", "5"), d("x::c", "5"), d("x::d", "6")],
    }
    per, groups = across.tables(programs)
    assert [g["id"] for g in groups] == ["2", "3"]
    assert per["port"]["within"] == 2 and per["port"]["shared"] == 1 and per["port"]["pairs"] == {"std": 1, "x": 0}
    assert per["std"]["shared"] == 2 and per["std"]["shared_not_trivial"] == 1
    assert per["x"]["within"] == 2 and per["x"]["by_kind"]["spec fn"] == [1, 1]
    assert not groups[0]["trivial"]  # the port's copy is not trivial
    # The lines are over the programs other than the port: 3 of 7, 2 of them not trivial.
    assert across.verdict(per, ["std", "x"]) == (7, 3, 2, "overlaps meaningfully")
    programs["x"] += [d(f"x::n{k}", f"n{k}") for k in range(40)]
    per, _ = across.tables(programs)
    assert across.verdict(per, ["std", "x"])[3] == "does not overlap on this material"
    text = across.report({"lang_bmb": "0" * 40, "bmb_packages": "1" * 40, "programs": programs})
    assert "| `x` | 44 |" in text and "Does not overlap on this material" in text
    print("ok")


if __name__ == "__main__":
    main()
