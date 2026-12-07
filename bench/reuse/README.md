# Reuse as the codebase grows (H-REUSE-L): the first measure, without a model

Registered 2026-12-07, before any count was made.

## The claim

**H-REUSE-L.** On one codebase, the definitions newly written per task fall as the codebase grows, and they fall more in a language where a definition is found by its contract than in one where it is found by name and text.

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

## Result

Not counted yet.
