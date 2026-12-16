#!/usr/bin/env python3
"""Self-check of crates.py on small made rows: the threshold, the two shares
(with a twin, foldable), within a crate and across crates, the trivial ones
left out, the splits, the largest groups and the verdict words; and of
crates_fetch.py: the licence rule, the build-script rule, the archive rule
and the selection, on made inputs (no network)."""
import io
import tarfile
import tempfile
from pathlib import Path

import crates
import crates_fetch


def fn(crate, n, k1, k0=None, k1p=None, stmts=5, exprs=30, trivial=False, unsafe=False, macro=False, kind="free fn"):
    return {"row": "fn", "crate": crate, "file": "src/lib.rs", "line": n, "name": f"f{n}", "path": f"f{n}",
            "kind": kind, "trait_impl": False, "nested": False, "has_unsafe": unsafe, "has_macro_call": macro,
            "stmts": stmts, "stmts_all": stmts, "exprs": exprs, "callees": 0, "trivial": trivial,
            "k0": k0 or f"{crate}-{n}", "k1": k1, "k1p": k1p or k1}


def counting():
    assert crates.over({"stmts": 3, "exprs": 1}) and crates.over({"stmts": 1, "exprs": 20})
    assert not crates.over({"stmts": 2, "exprs": 19})

    rows = [
        # a: form A three times (one copy trivial and under the threshold), B once, C once.
        fn("a", 1, "A", k0="same"), fn("a", 2, "A", k0="same"), fn("a", 3, "A", stmts=1, exprs=2, trivial=True),
        fn("a", 4, "B", unsafe=True), fn("a", 5, "C", k1p="CD", macro=True),
        # b: A once, B twice, D once (D meets C at K1' only).
        fn("b", 1, "A", kind="impl method"), fn("b", 2, "B"), fn("b", 3, "B", macro=True), fn("b", 4, "D", k1p="CD"),
        # c: forms nobody else has.
        fn("c", 1, "E"), fn("c", 2, "F", stmts=1, exprs=1, trivial=True),
        {"row": "file", "crate": "a", "file": "src/lib.rs", "fns": 5, "test_fns": 2, "bodiless": 1, "item_macros": 3},
        {"row": "parse_error", "crate": "c", "file": "src/bad.rs", "error": "1:1: x"},
        {"row": "skipped_file", "crate": "c", "file": "src/tests/t.rs", "reason": "a tests, benches or examples directory"},
        {"row": "crate", "crate": "a", "has_src": True, "files": 1, "skipped_files": 0, "parse_errors": 0, "fns": 5},
        {"row": "crate", "crate": "c", "has_src": True, "files": 3, "skipped_files": 1, "parse_errors": 1, "fns": 2},
    ]
    r = crates.count(rows)
    assert r["functions"] == 11 and list(r["crates"]) == ["a", "b", "c"]
    a = r["crates"]["a"]
    assert (a["functions"], a["over"], a["trivial"], a["has_unsafe"], a["has_macro_call"]) == (5, 4, 1, 1, 1)
    assert (a["test_functions_left_out"], a["without_body"], a["item_macros"]) == (2, 1, 3)
    assert r["crates"]["c"]["parse_errors"] == 1 and r["crates"]["c"]["skipped_files"] == 1
    assert r["parse_errors"] == [{"crate": "c", "file": "src/bad.rs", "error": "1:1: x"}]

    # K1, every function: A = {a1, a2, a3, b1}, B = {a4, b2, b3}, C, D, E, F alone.
    k1 = r["levels"]["k1"]["all"]
    assert k1["functions"] == 11 and k1["forms"] == 6
    assert k1["twin_within"] == 5       # a1, a2, a3 (A in a), b2, b3 (B in b)
    assert k1["twin_across"] == 7       # every member of A and of B
    assert k1["twin_either"] == 7
    assert k1["foldable"] == {"within": 3, "pooled": 5, "across": 2,
                              "share_within": round(3 / 11, 6), "share_pooled": round(5 / 11, 6), "share_across": round(2 / 11, 6)}
    assert k1["group_sizes"] == {"1": 4, "3": 1, "4": 1}
    assert k1["group_sizes_within"] == {"1": 6, "2": 1, "3": 1}
    # Without the trivial ones (a3, c2): of the 9, a1, a2, b2, b3 within; a1, a2, b1, a4, b2, b3 across.
    nt = k1["not_trivial"]
    assert (nt["functions"], nt["twin_within"], nt["twin_across"]) == (9, 4, 6)
    assert nt["share_within_of_all"] == round(4 / 11, 6) and nt["share_within"] == round(4 / 9, 6)
    assert nt["foldable"] == {"within": 2, "pooled": 4, "across": 2}
    # The splits are over whose twin it is.
    assert k1["split"]["has_unsafe"]["true"]["functions"] == 1 and k1["split"]["has_unsafe"]["true"]["twin_across"] == 1
    assert k1["split"]["has_unsafe"]["true"]["twin_within"] == 0
    # a5 (C, alone) and b3 (B, twice in b and once in a).
    assert k1["split"]["has_macro_call"]["true"] == crates.part(None, [False, True], [False, True], [0, 1])
    assert k1["split"]["has_macro_call"]["true"]["twin_within"] == 1
    assert k1["split"]["has_macro_call"]["false"]["functions"] == 9
    assert k1["by_kind"]["impl method"]["functions"] == 1 and k1["by_kind"]["impl method"]["twin_across"] == 1
    assert k1["by_crate"]["c"]["twin_either"] == 0 and k1["by_crate"]["b"]["twin_within"] == 2

    # Over the threshold a3 and c2 are not counted and are nobody's twin.
    over = r["levels"]["k1"]["over"]
    assert (over["functions"], over["twin_within"], over["twin_across"]) == (9, 4, 6)
    assert over["foldable"]["within"] == 2 and over["foldable"]["across"] == 2
    # K0: only a1 and a2 are the same text. K1': C and D meet across a and b.
    k0 = r["levels"]["k0"]["all"]
    assert (k0["twin_within"], k0["twin_across"], k0["foldable"]["pooled"]) == (2, 0, 1)
    k1p = r["levels"]["k1p"]["all"]
    assert (k1p["twin_within"], k1p["twin_across"]) == (5, 9)

    # The largest groups: by size, with the first place in the order of crate, file, line.
    big = over["largest"]
    assert [(g["form"], g["size"], g["crates"]) for g in big] == [("A", 3, 2), ("B", 3, 2)]
    assert big[0]["first"]["crate"] == "a" and big[0]["first"]["line"] == 1 and big[0]["per_crate"] == {"a": 2, "b": 1}
    assert big[0]["kinds"] == {"free fn": 2, "impl method": 1}
    assert crates.count(list(reversed(rows)))["levels"] == r["levels"], "the order of the rows does not show"

    # The verdict is read from K1 over the threshold: 4 of 9 within, 6 of 9 across.
    v = r["verdict"]
    assert v["functions"] == 9 and v["within"] == {"twins": 4, "share": round(4 / 9, 6), "word": "overlaps"}
    assert v["across"]["word"] == "overlaps"
    # The lines, exactly at their edges.
    w = lambda n, d, which: crates.word(n, d, crates.LINES[which])
    assert w(50, 1000, "within") == "overlaps" and w(49, 1000, "within") == "not separated"
    assert w(20, 1000, "within") == "not separated" and w(19, 1000, "within") == "does not overlap"
    assert w(20, 1000, "across") == "overlaps" and w(19, 1000, "across") == "not separated"
    assert w(5, 1000, "across") == "not separated" and w(4, 1000, "across") == "does not overlap"
    assert w(0, 0, "within") == "not separated"

    text = crates.report(r)
    assert "| K1, over the threshold | 9 | 4/9 (44.4%) | 6/9 (66.7%) | 2/9 (22.2%) | 2/9 (22.2%) | 9 | 4/9 (44.4%) | 6/9 (66.7%) |" in text, text
    assert "within a crate 4/9 (44.4%), **overlaps**" in text
    assert "- 3 in 2 crate(s): `a` `src/lib.rs:1` `f1` (free fn 2, impl method 1)" in text


def licences():
    ok = crates_fetch.licence_ok
    for good in ("MIT", "Apache-2.0", "MIT OR Apache-2.0", "MIT/Apache-2.0", "Apache-2.0 / MIT", "Unlicense OR MIT",
                 "(MIT OR Apache-2.0)", "MIT AND Apache-2.0", "Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT",
                 "0BSD OR MIT OR Apache-2.0", "mit or apache-2.0", "BSD-3-Clause OR (MIT AND Apache-2.0)"):
        assert ok(good), good
    for bad in ("", None, "BSD-3-Clause", "MPL-2.0", "(MIT OR Apache-2.0) AND Unicode-3.0", "Apache-2.0 WITH LLVM-exception",
                "MIT AND BSD-2-Clause", "ISC", "MIT OR", "(MIT", "MIT Apache-2.0", "non-standard", "MIT-0", "Apache-1.1"):
        assert not ok(bad), bad


def make_crate(name, version, files):
    """A `.crate` archive (gzip tar) of the files given, as bytes."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for path, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"{name}-{version}/{path}")
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def archives():
    plain = {"Cargo.toml": '[package]\nname = "x"\nversion = "1.0.0"\n', "src/lib.rs": "pub fn f() {}\n"}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        def verdict(files, n=[0]):
            n[0] += 1
            d = tmp / str(n[0])
            d.mkdir()
            root = crates_fetch.unpack(make_crate("x", "1.0.0", files), "x", "1.0.0", d)
            return crates_fetch.inspect(root)

        assert verdict(plain) == (None, "no build script")
        # A proc-macro crate.
        assert verdict({**plain, "Cargo.toml": plain["Cargo.toml"] + "[lib]\nproc-macro = true\n"})[0] == "a proc-macro crate"
        assert verdict({**plain, "Cargo.toml": plain["Cargo.toml"] + "[lib]\nproc_macro = true\n"})[0] == "a proc-macro crate"
        # A build script that only prints `cargo:` lines.
        only_prints = {**plain, "build.rs": 'fn main() { println!("cargo:rustc-cfg=x"); }\n'}
        assert verdict(only_prints) == (None, "build script build.rs: does not name OUT_DIR")
        # One that writes a file the source includes.
        writes = 'fn main() { let d = std::env::var("OUT_DIR").unwrap(); std::fs::write(format!("{d}/t.rs"), "").unwrap(); }\n'
        gen = {**plain, "build.rs": writes, "src/lib.rs": 'include!(concat!(env!("OUT_DIR"), "/t.rs"));\n'}
        assert verdict(gen)[0] == "the build script generates source (src/lib.rs includes from OUT_DIR)"
        spaced = {**plain, "build.rs": writes, "src/a/b.rs": 'include ! (\n  concat ! ( env ! ( "OUT_DIR" ) , "/t.rs" ) ) ;\n'}
        assert verdict(spaced)[0] == "the build script generates source (src/a/b.rs includes from OUT_DIR)"
        by_path = {**plain, "build.rs": writes, "src/lib.rs": '#[path = concat!(env!("OUT_DIR"), "/t.rs")]\nmod t;\n'}
        assert verdict(by_path)[0] == "the build script generates source (src/lib.rs includes from OUT_DIR)"
        # One that writes a file nothing includes as source (data read with include_bytes!).
        data = {**plain, "build.rs": writes, "src/lib.rs": 'static T: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/t.bin"));\n'}
        assert verdict(data) == (None, "build script build.rs: names OUT_DIR; no source file includes from it")
        # The script named in the manifest, and `build = false`.
        named = {**plain, "Cargo.toml": plain["Cargo.toml"].replace("\n", '\nbuild = "gen/b.rs"\n', 1), "gen/b.rs": writes,
                 "src/lib.rs": 'include!(concat!(env!("OUT_DIR"), "/t.rs"));\n'}
        assert verdict(named)[0].startswith("the build script generates source")
        off = {**gen, "Cargo.toml": plain["Cargo.toml"].replace("\n", "\nbuild = false\n", 1)}
        assert verdict(off) == (None, "no build script")
        assert verdict({**plain, "Cargo.toml": "not toml ["})[0].startswith("Cargo.toml does not parse")

        # Archives are not trusted: a path outside the crate's directory is refused.
        for bad in ("../evil.rs", "/abs/evil.rs", "x-1.0.0/../../evil.rs"):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as t:
                info = tarfile.TarInfo(bad)
                info.size = 1
                t.addfile(info, io.BytesIO(b"x"))
            d = tmp / ("bad" + str(abs(hash(bad))))
            d.mkdir()
            try:
                crates_fetch.unpack(buf.getvalue(), "x", "1.0.0", d)
            except crates_fetch.Refused:
                pass
            else:
                raise AssertionError(f"unpacked {bad}")
            assert not list(d.rglob("evil.rs")) and not (tmp / "evil.rs").exists()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            info = tarfile.TarInfo("x-1.0.0/link")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            t.addfile(info)
        d = tmp / "link"
        d.mkdir()
        try:
            crates_fetch.unpack(buf.getvalue(), "x", "1.0.0", d)
        except crates_fetch.Refused:
            pass
        else:
            raise AssertionError("unpacked a link")
        # An unpack directory that is not empty is refused.
        try:
            crates_fetch.unpack(make_crate("x", "1.0.0", plain), "x", "1.0.0", tmp / "1")
        except crates_fetch.Refused:
            pass
        else:
            raise AssertionError("unpacked into a directory that is not empty")


def selection():
    """`select` over a made ranking and a made registry: the rules in order,
    every rejection with its reason, and it stops at the number asked."""
    plain = {"Cargo.toml": '[package]\nname = "x"\n', "src/lib.rs": ""}
    registry = {
        "one": ("1.0.0", "MIT OR Apache-2.0", plain),
        "gpl": ("2.0.0", "GPL-3.0", plain),
        "derive": ("0.3.0", "MIT", {**plain, "Cargo.toml": '[package]\nname = "x"\n[lib]\nproc-macro = true\n'}),
        "gen": ("1.1.0", "Apache-2.0", {**plain, "build.rs": "fn main() {}", "src/lib.rs": 'include!(concat!(env!("OUT_DIR"), "/g.rs"));'}),
        "two": ("0.9.1", "MIT/Apache-2.0", plain),
        "gone": (None, None, None),
        "torn": ("1.0.0", "MIT", plain),
        "three": ("3.0.0", "MIT", plain),
        "never": ("1.0.0", "MIT", plain),
    }
    archives = {n: make_crate(n, v, files) for n, (v, _, files) in registry.items() if v}
    ranking = [{"rank": i + 1, "name": n, "recent_downloads": 1000 - i, "version": registry[n][0]} for i, n in enumerate(registry)]
    asked = []

    def version_of(name, version):
        asked.append(("version", name))
        _, licence, _ = registry[name]
        checksum = crates_fetch.sha256(archives[name])
        return {"num": version, "license": licence, "yanked": False, "checksum": "0" * 64 if name == "torn" else checksum}

    def archive_of(name, version):
        asked.append(("archive", name))
        return archives[name]

    with tempfile.TemporaryDirectory() as tmp:
        chosen, rejected, examined = crates_fetch.select(ranking, 3, version_of, archive_of, Path(tmp))
    assert [(c["name"], c["version"], c["rank"]) for c in chosen] == [("one", "1.0.0", 1), ("two", "0.9.1", 5), ("three", "3.0.0", 8)]
    assert all(c["sha256"] == crates_fetch.sha256(archives[c["name"]]) == c["crates_io_checksum"] for c in chosen)
    assert chosen[0]["licence"] == "MIT OR Apache-2.0" and chosen[0]["build_script"] == "no build script"
    assert [(r["name"], r["reason"]) for r in rejected] == [
        ("gpl", "licence: GPL-3.0"),
        ("derive", "a proc-macro crate"),
        ("gen", "the build script generates source (src/lib.rs includes from OUT_DIR)"),
        ("gone", "no version that is not yanked"),
        ("torn", "the archive's sha256 is not the checksum crates.io gives"),
    ]
    assert examined == 8 and ("version", "never") not in asked, "it stops when enough have passed"
    assert ("archive", "gpl") not in asked, "the licence is judged before the archive is fetched"
    # Not enough candidates is an error, not a shorter list.
    with tempfile.TemporaryDirectory() as tmp:
        try:
            crates_fetch.select(ranking[:3], 3, version_of, archive_of, Path(tmp))
        except crates_fetch.Refused:
            pass
        else:
            raise AssertionError("a short ranking gave a selection")


def main():
    counting()
    licences()
    archives()
    selection()
    print("ok")


if __name__ == "__main__":
    main()
