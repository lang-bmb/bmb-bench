# gate-d-h2: the histories of `gate-d` with complete statements

Not frozen yet: there is no `MANIFEST`, and the reference solutions have not been replayed on these files. No model has been run on this set.

## Why

In run 1 of `gate-d` (the reference model, `../results/gate-d/README.md`) both arms failed all eight history tasks, at the same steps and on the same cases. The cause is in the statements, not in the arms:

- `gate-d` removes every place that reports a diagnostic code (`sites: every`), up to 13 places on the Rust side.
- A step's statement showed two example rows, taken from the code's whole corpus.
- The judge compares the whole output of each case file byte for byte. 34 of the 90 judged cases asked for a message or a fix text that neither example showed, and that text is only in the removed statements and in `tests/`, which an arm cannot read.
- Every history has at least one such step, so no session could pass.

## What changed

Only the statements. The codes, the set-up, the cases and the reference solutions of each task are those of `gate-d` (`port_sets.py`: the same seed and counts, `emit: ["history"]`).

- A step's examples are taken from the cases that step is judged on, one of every *shape* its rows have (`port_replay.shape`: the message and the fix's message with what stands between backticks and every number taken out, and whether the fix replaces text). What differs between rows of one shape can be read off the source line the row points at.
- A step now shows 1 to 8 examples (it showed 1 or 2).

## How the results are read

- The history rows of run 1 of `gate-d` are left out of the verdict, with this reason. The rows stay in the results as they are.
- The other families of run 1 stand (64 tasks).
- Runs 2 and 3 take their histories from this set. Whether the two arms differ on it has not been measured.

## Not examined

- For one task (`h02`) it was reported that, after the set-up, wording of the removed diagnostics is still in the BMB side's remaining code and not in the Rust side's. This was not checked line by line, and the other tasks were not looked at for the same. With the statements complete both arms are shown the wording their cases ask for, so what is left in the code matters less than it did; it is still a difference between the arms' conditions, and it is looked at before the freeze.
