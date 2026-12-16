# Reuse as the codebase grows (H-REUSE-L): the first measure, without a model

Registered 2026-12-07, before any count was made.

## The claim

**H-REUSE-L** (`H-ACCRUE` in the claims of `lang-bmb`)**.** On one codebase, the definitions newly written per task fall as the codebase grows, and they fall more in a language where a definition is found by its contract than in one where it is found by name and text.

Refuted when (a) the BMB curve does not fall with size, (b) the Rust curve falls as much, or (c) finding costs as much as the writing it saves. The numbers of (a) to (c) are fixed when the measure with agents is registered; this page registers only the measure below, which decides whether that one is built.

All comparisons so far, gate D included, had both arms write the whole task. None of them can see "writes less".

## The first measure: an upper bound on what could have been reused

No model, no agent. It counts, on real code, how many definitions were written although an earlier definition already did what they promise. It is an upper bound: it says nothing about whether an agent would have looked.

Material: the compiler written in BMB (`selfhost/` of the `lang-bmb` checkout) and its Rust original (`compiler/src/`), at one commit named in the result. Generated histories are not used: their definitions are made alike.

**Order.** A definition's time is the commit time of the line that declares it (`git blame`). "Earlier" means an earlier time. The texts are those of the one commit, not of each past commit: a definition changed since is counted in its present form.

**BMB.** For each executable definition D that is not a test and not generated:

- *same form*: another earlier definition has the same normal form up to names (the compiler's `duplicates` query);
- *same signature*: an earlier executable definition C has the same parameter types and result type;
- *satisfies the contract*: D has at least one `ensures` clause other than `true`, C has the same signature, and a definition with D's signature, effects and contract whose body is the call of C on D's parameters passes the proof gate. Type parameters are compared by name; a C the probe cannot call (a type error) does not count.

D is *reusable (upper bound)* when an earlier C is of the same form or satisfies its contract.

**Rust.** For each function that is not a test: an earlier function has the same parameter types and result type (*same signature*). This is the amount findable by signature; whether the meaning matches is not checked, which is why the same count is reported for BMB beside the proved one.

**Reported.** Over all executable definitions and by halves of the order (the earlier half and the later half): the share with the same form, with the same signature, and reusable; for BMB also the share that carries an `ensures` clause at all; the number of probes and their CPU time.

## Line

- *Open the next layer* (a search tool, then the measure with agents): the reusable share is at least 10% of the executable definitions **and** it is higher in the later half than in the earlier half.
- Otherwise: *does not hold on this material*, recorded with the limits below.

## Limits known before counting

- One program, ported from a Rust original: its decomposition follows the original, so reusable pieces may be few by construction.
- A definition without an `ensures` clause cannot be found by contract. The share that has one bounds the result from above and is reported.
- The present texts stand in for the past ones.
- Whether smaller definitions are cheaper to prove, whether specification functions and lemmas are reused more than executable code, whether reuse widens the set an edit touches, and how often a comparison of contracts ends undecided are separate questions this count does not answer.

## Result (2026-12-07)

`lang-bmb` at `a3ec368b`, the compiler built from it, the port's proof cache of the product gate. `count.py bmb`, `count.py rust`, `count.py report`; the rows are in `results/`.

| | All | Earlier half | Later half |
| --- | --- | --- | --- |
| BMB: carries an `ensures` clause | 106 of 3559 (3.0%) | 36 of 1779 (2.0%) | 70 of 1780 (3.9%) |
| BMB: same form as an earlier definition | 79 of 3559 (2.2%) | 36 of 1779 (2.0%) | 43 of 1780 (2.4%) |
| BMB: an earlier definition satisfies its contract (proved) | 1 of 3559 (0.0%) | 0 of 1779 (0.0%) | 1 of 1780 (0.1%) |
| **BMB: reusable (upper bound)** | 80 of 3559 (2.2%) | 36 of 1779 (2.0%) | 44 of 1780 (2.5%) |
| BMB: same signature as an earlier definition | 761 of 3559 (21.4%) | 388 of 1779 (21.8%) | 373 of 1780 (21.0%) |
| Rust: same signature as an earlier function | 362 of 1925 (18.8%) | 143 of 962 (14.9%) | 219 of 963 (22.7%) |

331 probes through the proof gate (13 proved, 307 not proved, 11 the checker rejected), 16 s of CPU. The 65 executable definitions of the standard library were candidates and are not in the denominators.

**Verdict: does not hold on this material.** The reusable share is 2.2%, under the line of 10%. It is a little higher in the later half (2.5% against 2.0%), which the line asked for too, but the first condition fails by a wide margin. The search tool and the measure with agents are not opened on this evidence.

What the count shows besides the verdict:

- **Almost nothing can be found by contract because almost nothing carries one.** 3.0% of the port's executable definitions have an `ensures` clause; the rest promise only what the proof gate asks of every definition (no runtime error). The proved share is bounded by that 3.0% before any search.
- **What is reusable is reusable by form, not by contract.** 79 of the 80 are definitions with the same normal form as an earlier one, which the compiler's `duplicates` query already lists without a proof.
- **A contract that is satisfied is not yet a definition that can be reused.** Regardless of order, 10 definitions have another of the same signature that passes their contract, 13 pairs in all. Several pairs are definitions that do different things under the same weak contract (`table::level`, `table::turn_left` and `table::turn_right` satisfy one another's; `decls::first_of` is satisfied by `body::last_of`). A search by implication returns these as matches; whether the contract says enough is a separate question.
- **Signature alone finds a fifth in either language** (21.4% and 18.8%), and proof cuts it to 0.03% in BMB. The Rust number has no such check; it is not evidence that Rust code is more reusable.
- The order is coarse: the port's history in this checkout is 100 commits over three weeks, and definitions of one commit are not earlier than one another (12 of the 13 proved pairs are such ties).

Limits, as registered, and one more: the port is a translation, so its contracts are those its author needed for the proofs of safety, not specifications written to be found. A codebase written with contracts as its interface (the packages, once they grow) is the material this claim needs; this count does not speak for it.

## Across programs

Registered 2026-12-15, before the count; counted once. The measures above look inside one program. This one asks how many definitions have the same nameless form (the identity `bmb query duplicates` groups by) **in two programs**, on the BMB code there is: the port, the standard library, and the five packages of `bmb-packages`. No model and no probe (`across.py`; `test_across.py` checks its counts on made inputs).

A program's own definitions are those of its own files; what a standard-library unit or another package brings along is not counted as its own. The standard library is asked one unit file at a time and the answers are joined (given all its files at once, the compiler sees each definition under two paths). *Trivial*: the body is one expression (no `;`) and calls no definition or one.

Lines, set before counting, over the six programs other than the port: *overlaps* when at least 10% of their own definitions have the same form in another program, *overlaps meaningfully* when at least 5% do without the trivial ones, otherwise *does not overlap on this material*. The port is reported without a line.

Limits known before counting: seven programs by one author, who wrote the packages with the standard library open; they do different things. This is the material where the least overlap is expected, so the count neither supports nor refutes that code in an ecosystem repeats itself: that is a question about many independent authors. The identity is that of the form up to names; definitions equal by a law or by proof are not counted.

### Result (`results/across-2026-12-15.json`)

lang-bmb 28297bfd, bmb-packages 84a4f8c.

| Program | Own definitions | of which trivial | Same form within the program | Same form in another program | of which not trivial | fn | spec fn | proof fn | type |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `hex` | 40 | 19 | 0 | 2/40 (5.0%) | 0/40 (0.0%) | 0/14 | 2/23 | 0/0 | 0/3 |
| `hmac` | 17 | 10 | 0 | 1/17 (5.9%) | 0/17 (0.0%) | 0/8 | 1/9 | 0/0 | 0/0 |
| `percent_encoding` | 46 | 21 | 0 | 2/46 (4.3%) | 0/46 (0.0%) | 0/10 | 2/25 | 0/7 | 0/4 |
| `port` | 3934 | 701 | 244 | 6/3934 (0.2%) | 6/3934 (0.2%) | 0/3344 | 0/76 | 0/8 | 6/506 |
| `semver` | 90 | 21 | 0 | 5/90 (5.6%) | 2/90 (2.2%) | 0/42 | 3/31 | 0/9 | 2/8 |
| `siphash` | 46 | 15 | 0 | 2/46 (4.3%) | 2/46 (4.3%) | 0/17 | 0/19 | 0/6 | 2/4 |
| `std` | 483 | 315 | 8 | 7/483 (1.4%) | 0/483 (0.0%) | 0/133 | 7/326 | 0/17 | 0/7 |

The kind columns: definitions with the same form in another program / own definitions of the kind.

Pairs (the row's own definitions whose form is in the column's program):

| | `hex` | `hmac` | `percent_encoding` | `port` | `semver` | `siphash` | `std` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `hex` | — | 0 | 1 | 0 | 1 | 0 | 1 |
| `hmac` | 0 | — | 0 | 0 | 0 | 0 | 1 |
| `percent_encoding` | 1 | 0 | — | 0 | 1 | 0 | 1 |
| `port` | 0 | 0 | 0 | — | 2 | 4 | 0 |
| `semver` | 1 | 0 | 1 | 2 | — | 0 | 2 |
| `siphash` | 0 | 0 | 0 | 2 | 0 | — | 0 |
| `std` | 1 | 1 | 2 | 0 | 3 | 0 | — |

Forms in two or more programs: 10, holding 25 definitions.

The six programs other than the port: 19/722 (2.6%) of their own definitions have the same form in another program, 4/722 (0.6%) without the trivial ones. Lines: 10% and 5%. **Does not overlap on this material.**

The forms:

- spec fn, trivial: `semver: semver::digit`; `std: bytes::digit`; `std: num::digit`
- type: `port: codegen::Lay`; `port: wide::U128`; `siphash: siphash::Hash128`
- type: `port: sat::Cost`; `semver: semver::Num`
- type: `port: ast::Quantifier`; `port: ast::UnOp`; `siphash: siphash::Rounds`
- type: `port: refs::Site`; `semver: semver::Position`
- spec fn, trivial: `semver: semver::digits`; `std: num::digits`
- spec fn, trivial: `percent_encoding: percent_encoding::kept`; `std: base64::kept`; `std: bytes::kept`
- spec fn, trivial: `hex: hex::same`; `percent_encoding: percent_encoding::same`; `semver: semver::same`
- spec fn, trivial: `hex: hex::fits`; `std: base64::fits`
- spec fn, trivial: `hmac: hmac::same_upto`; `std: bytes::same_upto`

Read with the registration: the expectation was "does not overlap", and it does not. Every function-like form shared between programs is a one-line predicate (`digit`, `digits`, `kept`, `same`, `fits`, `same_upto`); the others are types of the same shape (a pair of `u64`, a two-variant enum) that mean different things. No executable `fn` and no `proof fn` has its form in another program.

## Found by its contract

`fits.py` is the device for the next question of H-REUSE-L: given a requirement (a declaration without a body: signature, effects, `requires`, `ensures`), which definitions of a repository meet it. It is a script over the compiler's rows and the proof gate; the compiler is not changed. Its self-check is `test_fits.py`; the one measure run with it is below.

- *Front.* The executable definitions with the same multiset of parameter types, the same result type and generics, and effects within the requirement's. Each way of matching the parameters by type is tried, up to six per candidate.
- *Judge.* A definition with the requirement's declaration whose body is the call of the candidate, given to `bmb verify --def`: once as written, once with `#[uses(..)]` of the spec fns the two contracts name.
- *Verdict.* `fits` (a probe is proved), `misses` (a clause is refuted with a counterexample), `undecided`, `unproved` (the candidate itself is not proved, so it never fits), `rejected` (no probe passes the checker).

The judgment is the gate's: a wrong `fits` would be a soundness defect of the gate, not of this script. What the script does not do: match a concrete requirement to a generic candidate by substitution, call methods, or try more than six parameter matchings (a definition with four parameters of one type, asked with the parameters reversed, is not found).

The repository is asked as programs: the port with the five packages of `bmb-packages` (they check as one program; the standard-library units they name come along), and each standard-library unit file on its own (a probe cannot be added to a library unit, and the library's files given beside the port collide with the port's unit `json`).

`fits.py questions` prints, without asking, the questions a measure would put about each definition that has a postcondition: its contract with one `ensures` clause left out or one `requires` clause added, with the parameters reversed, and with one spec fn replaced by a copy under a new name; `fits.py ask` asks them and, per body mutation of the definition that the gate rejects, checks that the mutant is not reported as fitting. With `--sample` it takes one mutant per definition: of the mutants the gate rejects, the one with the lowest site number.

### Result (`results/fits-2026-12-15.jsonl`, summary beside it)

One run, in series, with `--sample`: `lang-bmb` `28297bfd`, `bmb-packages` `84a4f8c`, Z3 4.15.4. 256 definitions with a postcondition (standard library 94, packages 73, port 89); 6,902 probes, 3,915 s of CPU.

| Condition | Questions | The definition found | Not found: the probe did not pass the checker | refuted | undecided |
| --- | ---: | ---: | ---: | ---: | ---: |
| (a) a mutant the gate rejects, asked with the definition's contract | 196 | 0 reported as fitting (the line: 0) | | | |
| (b) one `ensures` clause left out, or one `requires` clause added | 305 | 237 (77.7%) | 68 | 0 | 0 |
| (c) the parameters reversed | 176 | 144 (81.8%) | 27 | 5 | 0 |
| (d) one spec fn replaced by a copy under a new name | 196 | 167 (85.2%) | 23 | 4 | 2 |

- (a) No mutant was reported as fitting. Every one of the 196 was `unproved`: the script does not count a candidate that is not proved, so this condition checks the script's rule, not the solver. 30 of the 226 definitions that have mutants gave no question (no mutant of theirs was rejected by the gate, or their probe did not pass the checker), and 30 definitions have no mutant.
- (b) is below the registered line of 90% and above the line of 70%. All 68 misses, and all 118 over the three conditions, are of 30 definitions whose probe the checker refuses, for two reasons that are the script's: it writes no `-> ()` for a definition without a result (26 definitions, every one takes `&mut`), and it does not write out the type arguments of a generic candidate (5). Where the probe is well formed the definition was found in 237 of 237 (b), 144 of 149 (c) and 167 of 173 (d). The run is not repeated with the script mended.
- (c) The five refuted are definitions with four or six parameters of repeated types, where the reversed order is not among the six matchings tried. (d) The four refuted name a recursive spec fn, whose copy the solver does not see as the same; the two undecided are the two hashes of `siphash`.
- Other definitions fit too: 101 times over 48 pairs (58, 28 and 15 by condition). Under (b) this is expected (`hex::encode_upper` fits `hex::encode` with the clause about case left out).
- Of the 844, 409 and 579 candidates that passed the front, the median per question is 2 (maximum 66, 12, 66). All but two that fit did so as written, without unfolding.
- By material, found of asked: (b) standard library 75/129, packages 83/96, port 79/80; (c) 37/58, 51/61, 56/57; (d) 74/89, 52/65, 41/42. The port's definitions with a postcondition are few and simple; its numbers say little about contracts of function.

## The same predicate twice

`vocab.py` asks how much of the vocabulary of predicates (`spec fn`) is written twice across programs. Two predicates of different programs are *of the same form* when the compiler gives them the same `id` (taken from the rows of `across.py`), and *proved the same* when their parameter and result types are the same text and the gate proves a lemma with an empty body, `ensures f(args) == g(args)`, whose `#[uses]` lists both and everything they reach. A confirmed counterexample makes a pair `different`; everything else is `undecided`. The parameters are passed in the order written. A second table takes the packages in the order they entered the repository and gives, for each, how many of its predicates were already there under either rule. `vocab.py pairs` counts without asking the gate; `test_vocab.py` is the self-check.

### Result (`results/vocab-2026-12-15.json`)

One run: `lang-bmb` `28297bfd`, `bmb-packages` `84a4f8c`, Z3 4.15.4; 289 s of probe CPU.

| Pairs of the same signature text across programs | same | different | undecided |
| --- | ---: | ---: | ---: |
| without a recursive predicate (502) | 15 | 236 | 251 |
| with a recursive predicate (28) | 0 | 0 | 28 |
| all (530) | 15 | 236 | 279 |

Decided pairs are 251 of 530 (47.4%), below the registered line of 70%: **not measured**. What the run gives without a verdict: in the six programs other than the port, 19 of 433 predicates (4.4%) have one of the same meaning in another program (same form 15, proved the same 4 more). The 15 pairs proved the same are small predicates a package wrote again beside the standard library's (`same`, `kept`, `digit`, `digits`, `fits`, `is_hex`, `same_upto`). No lemma was refused by the checker. The saturation table (five points) is in the rows: 0.74 to 2.50 new predicates per executable definition, 0 to 3 predicates of what came before named.

## Above the leaves

`tree.py` measures what the upper nodes of a contract tree cost. A node is an executable definition with proof obligations; its depth is 0 when it calls no other executable definition of its program, else one more than the deepest it calls (a cycle is one node). Per node it takes the solver resource of the proof and three counts of lines (body, contract, proof text); the rules that split the lines are in the script. One check goes with it: a leaf's body is mutated and, when the leaf is still proved, the program is proved again over a warm cache; a proved upper node that is encoded again would mean its proof read the leaf's body. The same run counts, per `proof fn` and per executable definition, the definitions that call it. The programs are the standard-library unit files and the five packages; the port is not measured. `test_tree.py` is the self-check.

### Result (`results/tree-2026-12-15.json`)

One run: `lang-bmb` `28297bfd`, `bmb-packages` `84a4f8c`, Z3 4.15.4; 46 s of proof CPU. A first run stopped after 89 seconds on a leaf `bmb mutate` does not take, before any result was written; the script was mended and run once.

| Depth | Nodes | Resource per body line (median) | (Contract + proof text) per body line (median) |
| --- | ---: | ---: | ---: |
| 0 | 109 | 4,119 | 0.67 |
| 1 | 51 | 8,249 | 0.45 |
| 2 | 22 | 4,844 | 0.32 |
| 3 | 18 | 2,208 | 0.31 |
| 4 | 7 | 3,883 | 0.44 |
| 5 | 5 | 18,078 | 0.33 |
| 1 and above | 103 | 5,657 | 0.33 |

- The registered line (a median of at most 2 above the leaves, at least 30 such nodes) holds: **the tree stands at the depth of this material**, which is shallow (12 nodes at depth 4 or 5). The four upper nodes above 2 include the two round-trip theorems (`percent_encoding::round_trip`: 3 body lines, 16 of proof text).
- The check: 47 mutants of leaves that left the leaf proved; no proved node above the leaves was encoded again.
- Laws: 39 `proof fn`, median 1 caller (maximum 3), none called from another program; 224 executable definitions, median 1 (maximum 7), six called from another program. **Laws are not called more than executable definitions on this material.**

## The same form in real crates

Registered in the project's working records before the count; counted once on 2026-12-16 (result at the end of this section). The measures above count BMB code by one author. This one asks the question on Rust code by many: in real crates, how large is the share of functions whose form another function has, inside the crate and in another crate, and how does that share move as the form is made coarser. There is no result here until the count has been made once.

**Material** (`crates_fetch.py`, `crates-2026-12-16.json`). The ranking of crates.io by downloads of the last 90 days, copied on the day of registration, walked from the top; the first 20 crates that pass every rule, nothing picked or dropped by hand: the crate's default version (the highest that is not yanked); a licence expression that lets one use it under MIT or Apache-2.0; the `.crate` archive has the sha256 crates.io gives; not a proc-macro crate; no build script whose output the source includes (`include!` or `#[path]` from `OUT_DIR`, read from the text). The file holds the ranking down to the last crate examined, the 20 with version and sha256, and every rejected crate with the rule it failed. No crate source is kept in this repository: `crates_fetch.py fetch` downloads the archives, checks each sha256 and unpacks each into its own directory (paths checked, nothing in an archive is run).

**Unit.** A `fn` with a body: a free function, a method of an `impl`, a default method of a trait, also when it stands inside another function's body. Left out: what is under `#[cfg(test)]` (a `cfg` that holds only in a test build), `#[test]` and `#[bench]` functions, the files a `#[cfg(test)] mod name;` names, and directories named `tests`, `benches`, `examples`.

**Tool** (`rs-canon/`, Rust, reads syntax with `syn`; `cargo test` holds its rules on made inputs and on twelve pairs taken from the crates `hex` and `semver`). `rs-canon rows [NAME=]DIR..` prints one JSON line per function with its place, kind, flags (`has_unsafe`: the token `unsafe` is in its signature or body; `has_macro_call`), size (statements of the body block; expression nodes) and the sha256 of its form at three levels; `rs-canon show FILE.rs` prints the forms themselves.

- **K0**: the function's tokens from its signature (`const`/`async`/`unsafe`/`extern`, `fn`, name, generics, parameters, result, `where`) through its body. Whitespace and comments are gone, doc comments too; the function's own attributes and visibility are not part of it.
- **K1**: the syntax tree with the function's own name erased and every name the function declares replaced by a number in the order the tree is walked: its type, const and lifetime parameters, its parameters, the names bound by `let`, `if let`, `while let`, `match` arms, `for` and closure parameters, `for<'a>` lifetimes, labels. Scopes are lexical, so a `let` that shadows and a fresh name are the same form. Kept as written: `self`, `Self`, called paths, method and field names, types, literals, and every name the function does not declare (the generics of its `impl` included). Field shorthand is written out first (`S { a }` as `S { a: a }`). In a free function a call of its own name is erased with the name.
- **K1'**: K1 with every literal replaced by its kind.

Equal at K0 implies equal at K1 implies equal at K1'. K1 is meant to stand where the BMB side's `id` stands; it is not claimed to be the same relation.

**Counted** (`crates.py`, self-check `test_crates.py`), per level and per threshold (every function; the body has at least 3 statements or at least 20 expression nodes): the share of functions with a twin in the same crate and in another crate; the foldable share (per group its size less one, within crates and across); both without the trivial functions (one expression, at most one callee, as on the BMB side) and split by `has_unsafe` and `has_macro_call`; the sizes of the groups and the ten largest with one place each. The lines are on K1 over the threshold: within a crate at least 5% *overlaps*, under 2% *does not overlap*; across crates at least 2% and under 0.5%; between them *not separated*.

**Limits of the tool.**

- Macros are not expanded: a function a macro invocation produces is not seen (the item-level invocations are counted per file), and repetition stamped out by macros is not counted. The counts are lower bounds.
- Inside a macro invocation the tokens are not parsed. A local that stands there as a value is numbered by a token rule (not after `.` or `::`, not before a single `:` or as a macro's name); names the invocation binds itself and names inside format strings stay as written.
- A lone name in a pattern is read as a binding unless its first letter is upper case; syntax cannot tell a binding from a constant or a unit variant.
- No `cfg` is evaluated except the test rule: the alternatives of a `cfg` are all counted, so two variants of one function for two targets can be each other's twin.
- The files are every `.rs` file under `src/`; the module tree is not followed, so a file no module declares is counted, and a crate whose sources are elsewhere gives no functions (its `crate` row says `has_src: false`).
- Nested items inside a body are kept as written in the enclosing function's form.
- The statements of the threshold are those of the body block itself; `stmts_all` in the rows counts them at any depth.
- A file that does not parse is a `parse_error` row and is reported with the counts, never dropped silently.

**Result** (`results/crates-2026-12-16.json`; the rows, one per function with the three keys as hashes, in `results/crates-2026-12-16-rows.jsonl.gz`, sha256 of the unpacked rows `263c655c3387b420cdf1e3c9d78e834937b6aecae4bc95f41cc49410d04812b0`). 20 crates, 16,364 functions with a body outside tests, no file that did not parse. Over the threshold there are 2,130 functions (1,187 of them in `syn`): at K1, 70 (3.3%) have a twin in the same crate, between the registered lines of 5% and 2%, so **not separated**; none has a twin in another crate, under the line of 0.5%, so **does not overlap across crates**. K0 gives the same 70 and K1' gives 84 (3.9%): over the threshold, renaming finds nothing that the plain text does not, and the twins are generated or repeated trait bodies (`syn`'s generated `Debug` and `Hash`, `cfg`-split variants in `hashbrown` and `libc`). Without the threshold the share within a crate is 61.9%, but 8,926 of the 10,130 are the one-call wrappers of `windows-sys`; it says nothing about written code. The comparison with the BMB side through `rust2bmb` was dropped before the count: the translated text does not pass the checker, so no function had an `id` to compare.
