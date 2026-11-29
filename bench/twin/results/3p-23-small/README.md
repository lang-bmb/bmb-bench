# The small run before gate D's model runs

The unlearned control set (18 tasks: 9 comprehension, 5 rename, 3 replay, 1 history) in its three arms under the documentation condition `bare`, with `anthropic:claude-sonnet-5-5`, each task once and no retry (`run.sh`). Its purpose is the measured cost of a session per arm and per task kind, before the full set is run. Eighteen tasks once do not carry a comparison between arms.

| Arm | Success | Comprehension | Change | Tool calls | Tool errors | Requests | Input tokens | of which read from cache | Output tokens | Session time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `bmb` | 15/18 | 8/9 | 7/9 | 180 | 9 | 147 | 2,193,183 | 1,078,993 | 87,184 | 2,192 |
| `rust` | 15/18 | 8/9 | 7/9 | 178 | 2 | 127 | 2,608,237 | 1,139,398 | 36,636 | 689 |
| `unlearned` | 14/18 | 7/9 | 7/9 | 185 | 2 | 139 | 2,089,373 | 880,604 | 40,538 | 828 |

Input tokens are summed over the requests of a session, so a long session counts its context again at every request; about half was read from the cache.

Mean input tokens of a session by task kind:

| Kind | Tasks | `bmb` | `rust` | `unlearned` |
| --- | --- | --- | --- | --- |
| comprehension | 9 | 7,434 | 39,367 | 84,626 |
| rename | 5 | 99,587 | 9,180 | 28,996 |
| replay | 3 | 238,613 | 99,910 | 159,735 |
| history | 1 | 912,506 | 1,908,306 | 703,553 |

Failures: `c30-diag-e0811` (an incomplete answer), `t04-replay-e0428` (the same three corpus cases) and `h01-history-e1002` (no step passed) in all three arms; `c18-impact-axiom` in the unlearned arm only (precision 0.786).

The first row of each file (`c01-callers-is`) was the run that tried the path to the gateway; it is kept as that task's one run.
