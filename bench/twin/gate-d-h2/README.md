# gate-d-h2: the histories of `gate-d` with complete statements

Frozen (2026-12-01): `MANIFEST` lists the tasks, the fixture and the two prompts (`port_sets.py manifest gate-d-h2`), and `../test_gate_d_h2.py` is its gate. The reference solutions were replayed on these files before the freeze (below). No model has been run on this set.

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

## Checked before the freeze

- **Reference and weak solutions** (`pair.py check --tasks bench/twin/gate-d-h2 --jobs 2 --log L.jsonl`, compiler and product at lang-bmb `ce540df6`, the tasks' commit `57556550`): all 8 tasks in both arms. The reference solution passes every step in both arms (16 sessions), and each of the two weak solutions fails the check it names in both arms (32 sessions). The run was cut three times by a time limit and continued from its log.
- **What the set must stay** (`../test_gate_d_h2.py`): the generator writes these files. The tasks are the eight histories of `gate-d`, and a task differs from its `gate-d` task in the statements of its steps alone (codes, set-up, cases, reference and weak solutions are the same). Each step shows 1 to 8 examples, each a row its own cases print.

## Wording of the removed diagnostics left in the code after the set-up

It was reported for `h02` that, after the set-up, the wording of the removed diagnostics is still in the BMB side's remaining code and not in the Rust side's. All eight tasks were checked. For each step, the messages and fix messages its examples show were cut into literal fragments of at least three words, without what stands between backticks and without numbers. Each fragment was counted in each arm's code before the set-up (as the arm gets it) and after it.

- **The cause, when it happens:** the set-up removes the statements that report the code. A text a port builds in a separate statement before that one stays: in the BMB port the message is often built in a `let` (`let msg = cat3(..., "is not mutable")`), and in the Rust crate the fix text often is (`let hint = if .. { "take the parameter as .." } else { "declare it with `let mut`" }`).
- **Counts over the 40 steps:** 13 fragments are left only on the BMB side, and 13 only on the Rust side. Ten steps have such a fragment on one side or both.
  - BMB side only: h01 E1002 (2) and E0108 (2: the whole fix text, in `lexer.bmb`), h03 E0427 (1), h04 E0316 (1), h05 E0302 (1), h06 E0317 (1), h07 E0407 (1), h08 E0517 (1).
  - Rust side only: h05 E0232 (5) and E0314 (2).
  - Both: h02 E0408, where the BMB side keeps 2 fragments of messages (`is not mutable`, `needs a mutable`) and the Rust side keeps 5 of fix texts (`take the parameter as`, `declare it with`, `a for variable steps by itself; copy it into a let mut local`); and h06 E0202 (1 each).
- **How it is read:** neither arm is favoured over the set; the report for `h02` holds for its messages, and the reverse holds for its fixes. With the statements complete, both arms are shown every wording their cases ask for, so what is left in the code is a hint at where the statement was, not text the arm could not have had. Short fragments (`is not allowed`) also occur in other diagnostics, so the counts are an upper bound on what the set-up left.
