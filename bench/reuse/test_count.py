#!/usr/bin/env python3
"""Self-test of count.py: the parsers and the halves, without a compiler."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import count  # noqa: E402


def main() -> int:
    # A BMB signature: name, type parameters, parameters, named result.
    sig = "fn at<T: Copy>(self: &Im, kv: &[json::Member], f: Fn(u8, u8) -> bool) -> (r: Result<usize, String>)"
    name, generics, params, rname, rtype = count.parse_signature(sig)
    assert (name, generics, rname, rtype) == ("at", "<T: Copy>", "r", "Result<usize, String>"), (name, generics, rname, rtype)
    assert params == [("self", "&Im"), ("kv", "&[json::Member]"), ("f", "Fn(u8, u8) -> bool")], params
    assert count.parse_signature("fn go(x: u8)")[3:] == (None, "()")
    assert count.parse_signature("fn go() -> Vec<(u8, u8)>")[4] == "Vec<(u8, u8)>"
    # A unit's own types are written by full path; type parameters and other names stay.
    assert count.canon_type("&Vec<Im>", "ast_json", {"ast_json::Im"}, set()) == "&Vec<ast_json::Im>"
    assert count.canon_type("Option<T>", "u", {"u::T"}, {"T"}) == "Option<T>"
    assert count.unit_of("a::b::T::f", {"a", "a::b"}) == "a::b"
    # The probe: D's signature and contract over a call of C, `self` renamed.
    d = {"row": {"signature": "fn get(self: &Acc, k: usize) -> (r: u32)", "effects": "pure", "uses": ["small"],
                 "requires": ["k < self.n"], "ensures": ["r <= self.n"]}}
    text = count.probe_text(7, d, {"path": "calc::Acc::peek"})
    assert "fn reuse_probe_7(self0: &Acc, k: usize) -> (r: u32)" in text, text
    assert "requires k < self0.n," in text and "ensures r <= self0.n," in text and "#[uses(small)]" in text, text
    assert "{ calc::Acc::peek(self0, k) }" in text, text
    # Rust: comments, strings and test modules are not read; `self` takes the impl's type.
    src = '''
// fn commented(x: u8) {}
const S: &str = "fn in_string(x: u8) {}";
impl<'a> Model<'a> {
    pub fn get(&self, k: usize) -> Option<&'a str> { let c = '{'; None }
    fn set(&mut self, mut v: Vec<ast::Type>) where Self: Sized {}
}
fn free<T: Copy>(a: &[T], b: crate::ast::Type) -> T { a[0] }
#[cfg(test)]
mod tests {
    fn helper(x: u8) {}
}
'''
    fns = count.rust_functions(src)
    assert [(line, name) for line, name, _ in fns] == [(5, "get"), (6, "set"), (8, "free")], fns
    assert json.loads(fns[0][2]) == ["", ["&Model<>", "usize"], "Option<&str>"], fns[0][2]
    assert json.loads(fns[1][2]) == ["", ["&mut Model<>", "Vec<Type>"], "()"], fns[1][2]
    assert json.loads(fns[2][2]) == ["<T: Copy>", ["&[T]", "Type"], "T"], fns[2][2]
    # Halves: by time, then path.
    defs = [{"path": p, "time": t, "x": x} for p, t, x in [("a", 1, True), ("b", 2, False), ("c", 3, True), ("d", 4, True)]]
    assert count.halves(defs, lambda d: d["x"]) == {"all": [3, 4], "earlier": [1, 2], "later": [2, 2]}
    print("reuse count: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
