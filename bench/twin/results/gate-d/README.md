# Gate D's task measure: the reference model, run 1

The 72 tasks of the set `gate-d` (40 comprehension, 12 rename, 8 argument swap, 4 replay, 8 history of five steps) in the arms `bmb` and `rust`, with `anthropic:claude-sonnet-5-5`, each task once and no retry (`run.sh`). The judged condition is `port-rename-both` (every task); the control condition `port` runs the 20 refactoring tasks without the rename tool. A history task succeeds when its last step does.

This is one run of three. One run does not carry the gate's comparison; the figures below are what was measured.

## The judged condition (`port-rename-both`)

| Arm | Success | Comprehension | Rename | Swap | Replay | History | Tool calls | Tool errors | Requests | Input tokens | of which read from cache | Output tokens | Session time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `bmb` | 57/72 | 36/40 | 12/12 | 8/8 | 1/4 | 0/8 | 879 | 62 | 698 | 12,599,455 | 6,680,139 | 346,806 | 9,962 |
| `rust` | 55/72 | 32/40 | 12/12 | 8/8 | 3/4 | 0/8 | 844 | 26 | 607 | 10,389,410 | 4,767,192 | 180,020 | 3,350 |

Both arms succeed on 53 tasks. Only `bmb`: `c02-callers-query_rlimit`, `c05-callers-render_value`, `c18-impact-axiom`, `c34-state-timeouts` (the `rust` answers held extra definitions: precision 0.667 to 0.889). Only `rust`: `t02-replay-e0263`, `t03-replay-e0241` (the `bmb` changes built and left 4 and 1 corpus cases failing).

Failures in both arms: `c24-diag-e0806`, `c26-diag-w0907`, `c27-diag-w0915`, `c30-diag-e0811` (answers with precision 1.0 that miss definitions: recall 0.333 to 0.75), `t04-replay-e0428` (the same three corpus cases), and the eight history tasks.

Input tokens by task kind (the sum over the sessions of the kind):

| Kind | Tasks | `bmb` | `rust` |
| --- | --- | --- | --- |
| comprehension | 40 | 417,468 | 1,452,203 |
| rename | 12 | 60,683 | 92,301 |
| swap | 8 | 934,025 | 113,880 |
| replay | 4 | 1,257,827 | 1,195,480 |
| history | 8 | 9,929,452 | 7,535,546 |

Input tokens are summed over the requests of a session, so a long session counts its context again at every request.

## The history tasks

No history task succeeded in either arm, and the steps that passed are the same in both: the first steps pass, and from the first failed step on every later step fails.

| Task | Steps passed, `bmb` | Steps passed, `rust` | First failed step | Corpus cases failing there (both arms) |
| --- | --- | --- | --- | --- |
| `h01-history-e1002` | 0/5 | 0/5 | 1 | `replay-escapes`, `replay-summaries` |
| `h02-history-e0408` | 0/5 | 0/5 | 1 | `replay-methods`, `replay-places` and others (4 in `bmb`, 7 in `rust`) |
| `h03-history-e0216` | 2/5 | 2/5 | 3 | `replay-spec_mode`, `replay-traits` |
| `h04-history-e0308` | 3/5 | 3/5 | 4 | `replay-invariants` |
| `h05-history-e0213` | 2/5 | 2/5 | 3 | `replay-summaries` |
| `h06-history-e0604` | 2/5 | 2/5 | 3 | `replay-generics`, `replay-traits` |
| `h07-history-e0702` | 3/5 | 3/5 | 4 | `replay-strings` (and `replay-types` in `rust`) |
| `h08-history-e0701` | 2/5 | 2/5 | 3 | `replay-match` |

Every step built. A step's judgment runs the corpus cases of the steps before it too, so a case left failing fails every later step. The two arms stop at the same step on the same cases, which points at the step's statement or its cases rather than at an arm; this run does not tell which. With 0/8 in both arms the history kind does not separate the arms in this run, and it holds 79% (`bmb`) and 73% (`rust`) of the input tokens.

## The control condition (`port`)

| Arm | Success | Rename | Swap | Tool calls | Tool errors | Requests | Input tokens | of which read from cache | Output tokens | Session time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `bmb` | 20/20 | 12/12 | 8/8 | 259 | 28 | 204 | 2,083,395 | 882,362 | 170,562 | 4,164 |
| `rust` | 20/20 | 12/12 | 8/8 | 116 | 3 | 82 | 202,056 | 103,925 | 15,217 | 623 |

Without the rename tool the `bmb` arm spends about ten times the input tokens of the `rust` arm on the same refactorings, and both succeed on all twenty. With it (the judged condition) the rename tasks cost 60,683 against 92,301; the swap tasks, which the tool does not cover, stay costlier in `bmb`.

## The run

The four files sum to 25,274,316 input tokens (12,433,618 read from the cache) and 712,605 output tokens. The `bmb` arm of the judged condition was cut several times (the two-hour limit of a background command, and once the gateway's daily spending limit at 63 of 72 tasks) and went on from its rows; a task that was in flight when the run was cut ran again from its start, and no finished task ran twice.

## Runs 2 and 3

The judged condition only (`port-rename-both`), both arms, 72 tasks each (`run-h2.sh`): the 64 tasks that are not histories from the set `gate-d`, the 8 histories from `gate-d-h2` (the same tasks with complete statements). The history rows of run 1 are not part of the comparison: their statements were incomplete.

| Run | Arm | Success | Comprehension | Refactoring | Replay | History | Input tokens | Output tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | `bmb` | 60/72 | 36/40 | 20/20 | 1/4 | 3/8 | 15,800,711 | 433,599 |
| 2 | `rust` | 58/72 | 33/40 | 20/20 | 3/4 | 2/8 | 9,707,277 | 197,432 |
| 3 | `bmb` | 58/72 | 36/40 | 20/20 | 1/4 | 1/8 | 15,536,570 | 434,724 |
| 3 | `rust` | 57/72 | 32/40 | 20/20 | 3/4 | 2/8 | 9,743,551 | 196,947 |

The arms compared (`report.py diff` over the two runs, each run's two files joined): BMB minus Rust in success, and per task the ratio BMB / Rust of the mean session tokens the API counted (input and output), its median over the tasks with the exact order-statistic 95% interval.

| Kind | BMB successes (per run) | Rust successes (per run) | Difference, points (95% interval) | API tokens BMB / Rust: median (interval) |
| --- | --- | --- | --- | --- |
| comprehension | 36/40, 36/40 | 33/40, 32/40 | +8.8 (−7.1 to +24.6) | 0.29 (0.24 to 0.38) |
| rename | 12/12, 12/12 | 12/12, 12/12 | 0 | 0.71 (0.57 to 0.77) |
| swap | 8/8, 8/8 | 8/8, 8/8 | 0 | 7.85 (3.31 to 18.04) |
| replay | 1/4, 1/4 | 3/4, 3/4 | −50.0 (−75.2 to −1.8), provisional | 2.86 (four tasks: no interval) |
| history | 3/8, 1/8 | 2/8, 2/8 | 0 (−158.8 to +158.8) | 1.65 (1.58 to 2.58) |

The histories, per task (tokens are the mean of the two runs; steps passed of five, run 2 and run 3):

| Task | `bmb` tokens | `rust` tokens | Ratio | `bmb` succeeded | `rust` succeeded | Steps `bmb` | Steps `rust` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `h01-history-e1002` | 1,462,986 | 905,056 | 1.62 | no, no | no, no | 0, 4 | 0, 0 |
| `h02-history-e0408` | 3,908,988 | 2,445,058 | 1.60 | no, no | no, no | 0, 0 | 4, 4 |
| `h03-history-e0216` | 1,993,622 | 774,028 | 2.58 | yes, no | yes, yes | 5, 4 | 5, 5 |
| `h04-history-e0308` | 1,540,187 | 938,223 | 1.64 | no, no | no, no | 4, 4 | 4, 3 |
| `h05-history-e0213` | 1,326,636 | 797,356 | 1.66 | no, no | no, no | 2, 2 | 4, 4 |
| `h06-history-e0604` | 1,418,464 | 699,841 | 2.03 | yes, yes | yes, yes | 5, 5 | 5, 5 |
| `h07-history-e0702` | 941,757 | 370,767 | 2.54 | yes, no | no, no | 5, 3 | 0, 0 |
| `h08-history-e0701` | 869,346 | 550,789 | 1.58 | no, no | no, no | 4, 4 | 4, 4 |

Histories that did not pass their last step, over the two runs: 12 of 16 in `bmb`, 12 of 16 in `rust`. Three histories (`h01`, `h05`, `h08`) and one replay (`t04`) are judged on rows whose wording no statement shows (`unshown.py`), so neither arm can pass them. Without those three histories: five tasks, median ratio 2.03 (1.60, 1.64, 2.03, 2.54, 2.58; five tasks give no 95% interval), 6 of 10 not passed in each arm.

The run: the `bmb` arm was cut by the gateway's daily spending limit after 2 and 1 of its 8 histories and went on from its rows on another machine. The 13 sessions run there used a release build of the same compiler commit made on that machine (its bytes differ from the first machine's build; `test_gate_d.py`, `test_gate_d_h2.py` and `pair.py check` of `gate-d-h2` passed with it before the sessions) and ran two at a time. No session of the 13 reached a limit or was cut.

## The rows in other units

`cost.py` counts the judged rows of the three runs again in wall clock, model requests and weighted tokens (a stand-in for money: the weights have the shape of public price lists and are not a price), per task kind, and prints `cost.md`. It calls no model. What it was registered to answer: over the eight history tasks, is the ratio BMB / Rust of the requests at most 1.0, which is what "the proof gate pays back by shortening the repair loop" would look like in these rows. It is 1.48 (448 against 302, sums of the per-task medians of three runs), so these rows do not show that. Wall clock over all 72 tasks: 3.11 times (10,268 s against 3,304 s); the rename and swap tasks carry it (6.93 and 9.60 times), and the wall clock also holds the API's latency on days and hours that differ between the arms. Weighted tokens over the history tasks: 1.58 to 1.62 times, beside 1.69 unweighted by the same count. The count was registered over the three runs as they stand, so a history task's median takes its run 1 row too, whose statement was the incomplete one (the comparison above leaves those rows out).
