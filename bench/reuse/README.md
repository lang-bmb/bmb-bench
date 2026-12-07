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
