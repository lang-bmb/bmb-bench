#!/usr/bin/env python3
"""Self-check of tree.py on made inputs: the line rules, the depths, the
callers and the report's words."""
import tree

SRC = """mod u {
    #[effects(pure)]
    #[uses(good)]
    fn f(a: &[u8], n: usize) -> (r: usize)
        requires n <= a.len(),
        ensures r <= n,
    {
        let mut i = 0;
        // a note
        while i < n
            invariant i <= n,
            decreases n - i,
        {
            proof {
                grows(a, i);
            }
            i = i + 1;
        }
        assert(i == n);
        lemma::step(a, i);
        i
    }

    spec fn good(a: &[u8]) -> bool {
        a.len() > 0
    }
}""".split("\n")


def rules():
    # body: let, while, {, i = i + 1, }, i = 6; contract 2; proof text:
    # uses, invariant, decreases, the three lines of the block, assert, the law.
    assert tree.lines(SRC, 4, {"step"}) == (6, 2, 8), tree.lines(SRC, 4, {"step"})
    assert tree.lines(SRC, 4, set()) == (7, 2, 7)
    assert tree.lines(SRC, 24, set()) == (1, 0, 0)
    calls = {"a": {"b", "x::lib"}, "b": {"c"}, "c": {"b"}, "d": {"d"}, "e": {"a", "d"}}
    assert tree.depths({"a", "b", "c", "d", "e"}, calls) == {"a": 1, "b": 0, "c": 0, "d": 0, "e": 2}
    node = lambda p, d, body, contract, proof: {"program": "p", "path": p, "depth": d, "status": "verified", "obligations": 1,
                                                "rlimit": 100 * body, "body": body, "contract": contract, "proof": proof}
    result = {"lang_bmb": "0" * 40, "bmb_packages": "1" * 40, "cpu_s": 0.0,
              "nodes": [node("p::leaf", 0, 4, 1, 0)] + [node(f"p::up{i}", 1, 2, 3, 3) for i in range(30)],
              "defs": [{"path": "p::leaf", "kind": "fn", "program": "p"}, {"path": "p::law", "kind": "proof fn", "program": "p"},
                       {"path": "std::u::g", "kind": "fn", "program": "std"}],
              "callers": [["p", "calls", "p::leaf", "p::up0", True], ["p", "proof_calls", "p::law", "p::up0", True],
                          ["p", "proof_calls", "p::law", "p::up1", True], ["p", "calls", "std::u::g", "p::up0", False]],
              "checks": {"p": [{"leaf": "p::leaf", "site": 0, "encoded": ["p::leaf"], "above_encoded": []}]}, "port_laws": {"x::l": 0}}
    by = tree.called(result)
    assert by["p::law"] == [{"p::up0", "p::up1"}, set()] and by["std::u::g"] == [set(), {"p::up0"}]
    text = tree.report(result)
    assert "| 1 | 30 | 100, 100 | 1.50, 1.50 | 1.50, 1.50 | 3.00 |" in text, text
    assert "The tree stands only where it is shallow" in text and "encoded again in 0." in text
    assert "not measured (fewer than 30 laws)" in text
    result["checks"]["p"][0]["above_encoded"] = ["p::up0"]
    assert "A defect to report" in tree.report(result)


if __name__ == "__main__":
    rules()
    print("ok")
