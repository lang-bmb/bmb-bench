# Third-party sources

Some task sets are derived from other projects. Each keeps the license of its source, and the license text
travels with the set.

| Set | Source | License | Where the license text is |
| --- | --- | --- | --- |
| `bench/brb-hard` | QuixBugs (D. Lin, J. Koppel, A. Chen, A. Solar-Lezama, "QuixBugs: A Multi-Lingual Program Repair Benchmark Set Based on the Quixey Challenge", SPLASH Companion 2017; <https://github.com/jkoppel/QuixBugs>). The twelve tasks restate its problem descriptions and reimplement its documented defects; its code is not copied (`bench/brb-hard/README.md`) | MIT | `bench/brb-hard/QUIXBUGS-LICENSE` |
| `bench/bvb` and the sets generated from it (`bvb-write`, `bvb-diff`, `bvb-ast`, `bvb-write-lean`, `bvb-write-probe`, `bvb-write-stateless`, `bvb-write-undecided`, and the items of `review` and `intent`) | public Verus tasks (Verus-Bench, Vericoding), pinned commits and selection record in `bench/bvb/sources.py` and `bench/bvb/SOURCES.md` | as recorded per source | `bench/bvb/licenses/` |
| `bench/inflate-change` | `miniz_oxide` 0.9.1 (<https://github.com/Frommi/miniz_oxide>), `MIT OR Zlib OR Apache-2.0`, used under the MIT license. `crate/src` is a translation of the `inflate` package of `bmb-packages`, which is a port of the decoder of that crate; `crate/tests/cases.txt` holds cases from its tests and `crate/tests/reference.txt` results it computed | `bench/inflate-change/LICENSE-MIT-origin` |
| `bench/reuse/rs-canon/tests/pairs.rs` | thirteen functions quoted from the crates `hex` 0.4.3 (<https://github.com/KokaKiwi/rust-hex>, commit `b2b4370b5bf021b98ee7adc92233e8de3f2de792`; Copyright (c) 2013-2014 The Rust Project Developers, Copyright (c) 2015-2020 The rust-hex Developers) and `semver` 1.0.28 (<https://github.com/dtolnay/semver>, commit `7625c7aa3f0e8ba21e099d1765bcebcb72aa8816`; David Tolnay), as test inputs of the canonicaliser, some with one stated edit | MIT OR Apache-2.0, used under MIT | the notice is at the head of the file; the MIT text is `LICENSE-MIT` |

## Written for this project

These parts refer to work outside the project but copy nothing from it.

| Part | What it is |
| --- | --- |
| `bench/game` | BMB programs for four tasks of the Computer Language Benchmarks Game (<https://benchmarksgame-team.pages.debian.net/benchmarksgame/>) and single-threaded Rust references in `ref/`. The programs and the references were written for this project from the public descriptions of the algorithms; no submission of the Benchmarks Game is copied. The expected outputs (`*.out`) are what these programs print for the stated arguments |
| `bench/lib/sha2_crate` | a small program of this project that depends on the `sha2` crate (`=0.11.1`) from crates.io. Cargo fetches the crate when the program is built; no source of the crate or of its dependencies is in this repository. The `Cargo.lock` only names them |
| `bench/reuse/rs-canon` | a small program of this project that depends on the `syn` crate (`=2.0.119`) and, with it, `proc-macro2`, `quote` and `unicode-ident` from crates.io. Cargo fetches them when the program is built; no source of theirs is in this repository. The `Cargo.lock` only names them. The crates the program is run on are not in this repository either: `bench/reuse/crates-2026-12-16.json` names them by version and sha256 |
| `bench/twin/fixtures/stk` | a small stack-machine program in BMB and in Rust with a corpus of inputs and outputs, written for this project |
