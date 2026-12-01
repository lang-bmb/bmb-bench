# 2a14e: BCB measurement at N=1,000 and 10,000 (H-AMORT, G7)

`2a14e` is the label of this measurement. What follows is registered before the first `suite` row (2026-11-10).

## Conditions

- **Plan:** `bcb.py suite` runs `SUITE` in order. For every history the arms (`rust`, `b1`, `b0`, `defects`) run separately.
  - When interrupted, the same command continues where it stopped.
  - The result header line has the commit, the MANIFEST and the compiler's hash.
- **Compiler:** only the copy that `suite` makes at `W/bin/bmb` the first time it runs.
- **Overlap:**
  - It may overlap with model sessions of a BMB arm (measured in `../inf19/`).
  - It does not overlap with judging that runs compilation, the gate or `cargo test` (BCB README). Such work is done only between chunks of the run.
  - Any stretch that did overlap is stated in the record.
- **CPU pinning:** none. The condition that `../inf19/` checked was without pinning.

## Verdict

1. **The verdict lines are those of ADR-0042 §5.**
   - Condition 1: refuted if C_B1 ≥ C_R1 at N = 10,000, K = 1,000, 0 events. `body-heavy` and `contract-heavy` are looked at separately.
   - Condition 2: the firewall comparison.
   - Condition 3: refuted if C_B1 > C_R1 at 4 events.
   - Condition 4: refuted if the defect detection rate of B1 < that of R2.
2. **Band of host variation (`../inf19/`).** When the ratio C_B1/C_R1 of condition 1 or 3 is between 0.9 and 1.1, that item is written as **cannot be judged (host variation)**.
   - Reason: the two arms are different runs, and the absolute CPU moved by up to about 9% between runs.
   - Outside the band the verdict is that of ADR-0042 §5.
   - The band applies to both sides alike. 0.9 to 1.0 is not called "supported" either.
3. **G7 (ROADMAP) is read from the results above.** The criterion is "at or below the Rust twin with test selection and caching, and defect detection equal or better".

## Record of the run

Rows are in `rows/<history>.<arm>.jsonl`. The compiler is the build of `lang-bmb` `cb427293` (its hash is in each header line).

- **2026-11-30, first stretch (about two hours, nothing else running on the machine).** Complete: `body-only-1k` (rust, b1), `body-heavy-1k` (rust, b1, b0, defects), `contract-heavy-1k` (rust). Cut off by the time limit of the session's background job inside `contract-heavy-1k` b1 (439 rows); `suite` continues from there. No stretch overlapped with compilation, the gate or `cargo test`.
- Not a verdict (the verdict lines are at N = 10,000): at N = 1,000, C_B1/C_R1 is 0.394 on `body-only` (0.407 with 4 events) and 0.374 on `body-heavy` (0.388). Planted defects on `body-heavy`: B1 364 of 804, R2 236 of 804.
- **2026-11-30 to 12-01, second stretch (two hours, nothing else running).** The part at N = 1,000 is complete: `contract-heavy-1k` (b1 from row 437, b0, defects), `body-only-1k` defects, `body-heavy-1k` at depths 2 and 6 (rust, b1). `body-heavy-10k` rust had begun (71 rows). During this stretch two commits were made to this repository (a draft task set and a draft harness, neither read by `bcb.py`); the header line of each file names the commit it started under.
- N = 1,000, not a verdict:

  | History | C_R1 | C_B1 | C_B1/C_R1 | with 4 events | Planted defects caught: B1, R2 |
  | --- | ---: | ---: | ---: | ---: | --- |
  | `body-only` | 1,240.9 s | 488.4 s | 0.394 | 0.407 | 351 of 722, 183 of 722 |
  | `body-heavy` | 1,381.2 s | 516.1 s | 0.374 | 0.388 | 364 of 804, 236 of 804 |
  | `contract-heavy` | see `bcb.py table` | 483.3 s | 0.337 | 0.350 | 360 of 866, 274 of 866 |

  B0 (a new cache at every sampled commit, estimated over the history): 7,851.7 s on `body-heavy`, 6,607.6 s on `contract-heavy`.
- **2026-12-01, third stretch (two hours, nothing else running).** `body-heavy-10k` rust from row 71 to 680.
- **2026-12-01, fourth stretch (two hours, nothing else running). `body-heavy-10k`: bcb suite: body-heavy-10k rust from commit 677;bcb suite: body-heavy-10k b1 from commit 0;**
- **2026-12-01, fifth and sixth stretches (two hours each, nothing else running). `body-heavy-10k` b1 complete, b0 begun, `contract-heavy-10k` rust begun. `body-heavy` at N = 10,000: C_R1 13,596.1 s, C_B1 7,642.2 s, C_B1/C_R1 0.562 (0.586 with 4 events).**
- **2026-12-01, seventh stretch (two hours, nothing else running on this machine). `contract-heavy-10k` rust to row 625.**
- **2026-12-01, eighth stretch: the process stopped after about 30 commits of `contract-heavy-10k` rust (it had been started outside the job runner and did not survive the shell); the rest of the two hours measured nothing. Resumed from the last whole row.**
- **2026-12-01, ninth stretch (two hours, nothing else running on this machine). `contract-heavy-10k` rust complete, b1 to row 264.**
- **2026-12-01, tenth stretch (two hours, nothing else running on this machine). `contract-heavy-10k` b1 and b0 complete; `body-only-10k` rust begun. `contract-heavy` at N = 10,000: C_R1 16,340.3 s, C_B1 7,947.2 s, C_B1/C_R1 0.486 (0.508 with 4 events).**

## The registered conditions, read on 2026-12-01 (not final)

Read mechanically from the rows above with `bcb.py table`; the host band of the Verdict section applies to conditions 1 and 3.

| Condition (ADR-0042 §5) | Scope | Value | Reading |
| --- | --- | --- | --- |
| 1. C_B1 ≥ C_R1 at N = 10,000, K = 1,000, 0 events | `body-heavy` | 0.562 | not refuted (outside the band) |
| 1. | `contract-heavy` | 0.486 | not refuted (outside the band) |
| 2. B1 re-proofs per commit ≥ definitions R2's tests execute, `body-only` | N = 1,000 | 0.50 against 36.06 | not refuted |
| 2. | N = 10,000 | — | `body-only-10k` still running |
| 3. C_B1 > C_R1 at 4 events, per profile | `body-heavy` N = 1,000 / 10,000 | 0.388 / 0.586 | not refuted |
| 3. | `contract-heavy` N = 1,000 / 10,000 | 0.350 / 0.508 | not refuted |
| 3. | `body-only` N = 1,000 / 10,000 | 0.407 / — | N = 10,000 still running |
| 4. Defect detection, all profiles combined, B1 < R2 | N = 1,000 (the plan's defect runs) | B1 1,075 of 2,392, R2 693 of 2,392 | not refuted |

The verdict on H-AMORT is written when `body-only-10k` is complete. Seen along the way, not a condition: the ratio grows with size (0.37 to 0.56 on `body-heavy`), because B1's per-commit cost is a fixed cost of the command (keys computed for every definition each run), not re-proof; this compiler is the frozen copy and does not have the later fixes of that cost.
- **2026-12-01, eleventh stretch (two hours; nothing heavy on this machine; commits of other files of this repository were cherry-picked onto main during it, see git log). `body-only-10k` rust to row 690.**
- **2026-12-01/02, twelfth stretch (two hours, nothing else running on this machine). bcb suite: body-only-10k rust from commit 687;bcb suite: body-only-10k b1 from commit 0;**
- **2026-12-01, thirteenth stretch.** `body-only-10k` b1 complete; `suite` reported the plan complete. `body-only` at N = 10,000: C_R1 11,117.6 s, C_B1 7,524.2 s, C_B1/C_R1 0.677 (0.707 with 4 events); B1 re-proofs per commit 0.42 against 40.07 definitions R2's tests execute.

## Verdict (2026-12-01)

Every refutation condition of ADR-0042 §5 was read on the complete plan, one run, without retry:

| Condition | Scope | Value | Result |
| --- | --- | --- | --- |
| 1. C_B1 ≥ C_R1 at N = 10,000, K = 1,000, 0 events | `body-heavy` | 0.562 | not refuted |
| | `contract-heavy` | 0.486 | not refuted |
| 2. B1 re-proofs per commit ≥ definitions R2's tests execute, `body-only` | N = 1,000 | 0.50 against 36.06 | not refuted |
| | N = 10,000 | 0.42 against 40.07 | not refuted |
| 3. C_B1 > C_R1 at 4 events | `body-heavy` N = 1,000 / 10,000 | 0.388 / 0.586 | not refuted |
| | `contract-heavy` | 0.350 / 0.508 | not refuted |
| | `body-only` | 0.407 / 0.707 | not refuted |
| 4. Defect detection, all profiles, B1 < R2 | N = 1,000 | B1 1,075 of 2,392, R2 693 of 2,392 | not refuted |

No value fell inside the host band (0.9 to 1.1). **H-AMORT is not refuted in the scope of this corpus**, and G7 (at or below the Rust twin with test selection and caching, with defect detection equal or better) is met there.

What the verdict does not say, recorded with it:

- The corpus is generated (ADR-0042, Consequences): definitions without structs, lighter to prove and test than real code. The claim is made in this scope only.
- The ratio grows with size: 0.374 to 0.562 (`body-heavy`), 0.337 to 0.486 (`contract-heavy`), 0.394 to 0.677 (`body-only`) from N = 1,000 to 10,000. Re-proofs per commit did not grow; B1's per-commit cost is a fixed cost of the command that grows with the program (every definition's keys computed on every run). Read as a trend only, a program a few times larger than N = 10,000 could reach the band with this compiler.
- The compiler measured is the frozen copy (`lang-bmb` `cb427293`). Later commits remove part of that fixed cost (warm `verify --cache` about 40% less on a tree of 7,485 definitions); that is not measured here and changes nothing above.
- The break-even k*(W) needs the write cost W of the BRB measurement and is not filled in here.
