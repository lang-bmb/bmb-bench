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
