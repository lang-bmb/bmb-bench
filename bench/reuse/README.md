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

`fits.py` is the device for the next question of H-REUSE-L: given a requirement (a declaration without a body: signature, effects, `requires`, `ensures`), which definitions of a repository meet it. It is a script over the compiler's rows and the proof gate; the compiler is not changed. **No measure has been run with it**: what is here is the device and its self-check (`test_fits.py`).

- *Front.* The executable definitions with the same multiset of parameter types, the same result type and generics, and effects within the requirement's. Each way of matching the parameters by type is tried, up to six per candidate.
- *Judge.* A definition with the requirement's declaration whose body is the call of the candidate, given to `bmb verify --def`: once as written, once with `#[uses(..)]` of the spec fns the two contracts name.
- *Verdict.* `fits` (a probe is proved), `misses` (a clause is refuted with a counterexample), `undecided`, `unproved` (the candidate itself is not proved, so it never fits), `rejected` (no probe passes the checker).

The judgment is the gate's: a wrong `fits` would be a soundness defect of the gate, not of this script. What the script does not do: match a concrete requirement to a generic candidate by substitution, call methods, or try more than six parameter matchings (a definition with four parameters of one type, asked with the parameters reversed, is not found).

The repository is asked as programs: the port with the five packages of `bmb-packages` (they check as one program; the standard-library units they name come along), and each standard-library unit file on its own (a probe cannot be added to a library unit, and the library's files given beside the port collide with the port's unit `json`).

`fits.py questions` prints, without asking, the questions a measure would put about each definition that has a postcondition: its contract with one `ensures` clause left out or one `requires` clause added, with the parameters reversed, and with one spec fn replaced by a copy under a new name; `fits.py ask` asks them and, per body mutation of the definition that the gate rejects, checks that the mutant is not reported as fitting. With `--sample` it takes one mutant per definition: of the mutants the gate rejects, the one with the lowest site number.
