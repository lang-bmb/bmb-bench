# Tool layer, change 1: does a writable `slice` and a shorter `overview` lower the cost?

Registered before the run (2026-12-07). Judges no claim of the language: gate D stands as judged whatever this shows.

## What changed

The compiler's tools, by its decision record ADR-0182: `slice` shows an `impl` function inside the head of its block (the text `write` takes), E0310 on a `self` outside an `impl` names the block, and `overview` shows at most 120 bytes of a unit's summary. The diagnosis sessions (`../gate-d-diagnosis/`) are where these came from.

## The run

- Tasks: `r15-swap-relevant_axioms`, `r16-swap-oblige_given`, `t01-replay-e1001`, `t03-replay-e0241` (set `gate-d`) and `h07-history-e0702` (set `gate-d-h2`): five of the six diagnosis tasks. `h03` is left out for its cost (about two million tokens a run).
- Arm `bmb` only, condition `port-rename-both`, the reference model, each task once and no retry, with session records: as in the diagnosis sessions. The only difference is the compiler (`BMB`): the one built from the commit that carries ADR-0182. The fixture and the tasks are the same.
- One run. `run.sh` is the command.

## What it is compared with

The same five tasks in the BMB arm with the compiler before the change:

| | run 2 | run 3 | diagnosis |
| --- | --- | --- | --- |
| API tokens (input and output) | 2,004,162 | 1,527,106 | 1,577,014 |
| Requests | 102 | 87 | 94 |
| Writes refused with E0310 (session records) | | | 7, in 7 of the 9 sessions |
| Writes refused, any reason | | | 12 |

## Lines

1. **The round trip**: writes refused with E0310. *Removed* at 1 or fewer; otherwise *not removed*.
2. **Requests**: *lower* at 86 or fewer (below each earlier run); *higher* above 102; otherwise *within the spread*.
3. **API tokens**: *lower* below 1,527,106 (below each earlier run); *higher* above 2,004,162; otherwise *within the spread*.

Reading: the change is said to lower the cost on these tasks only when line 1 is *removed* and line 3 is *lower*. Line 1 *removed* with line 3 *within the spread* reads "the round trip is gone; one run does not show a change of cost". Line 1 *not removed* reads "the change did not do what it was made for". The successes (earlier: 4 of 4 tasks other than the history in the diagnosis, the history at 1 of 5 steps) are reported; a loss of a success that passed in all three earlier runs (`r15`, `r16`, `t01`) is reported as a regression to look into.

One run cannot bound the spread: the three earlier runs differ by 1.31 times in tokens. That is why the lines ask for a result outside what the earlier runs cover.

## Result (2026-12-07)

The compiler built from `lang-bmb` `2ffe5397` (the commit with ADR-0182), one run, `bmb.jsonl` and `sessions/`.

| | run 2 | run 3 | diagnosis | **after the change** |
| --- | --- | --- | --- | --- |
| API tokens (input and output) | 2,004,162 | 1,527,106 | 1,577,014 | **1,684,571** |
| Requests | 102 | 87 | 94 | **86** |
| Writes refused with E0310 | | | 7 | **0** |
| Writes refused, any reason | | | 12 | **2** |
| Input tokens per request (session records) | | | 16,213 | 19,026 |
| Bytes of an `overview` result | | | 32,569 | 13,091 |
| Successes of the four tasks other than the history | 3 | 3 | 4 | 3 (`t03` fails, as in runs 1 to 3) |
| The history `h07`, steps passed of 5 | 5 | 3 | 1 | 5 |

By the lines:

1. **The round trip: removed.** No write was refused with E0310 (7 before). The two refusals left are type errors of the agent's own edit.
2. **Requests: lower**, at the line (86; each earlier run had more).
3. **API tokens: within the spread** (above run 3 and the diagnosis, below run 2).

**Reading, as registered: the round trip is gone; one run does not show a change of cost.** The change did what it was made for, and the cost of these tasks stays inside what three runs of the unchanged compiler cover. The input per request did not fall although `overview` is 2.5 times shorter: one task (`t01`, 404,661 tokens against 157,658 to 230,740 before) outweighs what the others saved. No success that held in all earlier runs was lost.

What this leaves: the refusals were about 8% of the tokens in the diagnosis sessions, and the spread between runs is 31%. A change of this size cannot be seen in one run of five tasks; seeing it needs repeated runs, which this page did not register.
