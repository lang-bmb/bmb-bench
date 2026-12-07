# Diagnosis sessions after gate D

Outside the measurement: nothing here judges a claim. Six tasks of gate D's set where the BMB arm cost the most against the Rust arm (two argument swaps, two replays, two histories of five steps), run once more in both arms with session records (`PAIR_SESSIONS`): every tool call with its arguments and the result the model got, and each request's tokens. Same model, condition (`port-rename-both`) and compiler as runs 2 and 3.

| File | What |
| --- | --- |
| `bmb.jsonl`, `rust.jsonl` | the rows, as `pair.py run` writes them |
| `sessions/` | a record per session (a history has one per step) |
| `analyze.py DIR ARM` | per session: requests, tokens, writes and their errors, what a write of only the changed lines would have sent |
| `attribute.py DIR ARM` | the input tokens by what entered the context, each item charged for every request after it |

Tokens of the six tasks: `bmb` 3,639,887, `rust` 1,306,880. Successes: `bmb` 4 of 6 (the two histories ended at 4 and 1 of 5 steps), `rust` 6 of 6. The Rust arm's history `h03` was cut once by a restart of the machine at its third step and ran again from its start.

What the records show, over 14 sessions an arm:

| | `bmb` | `rust` |
| --- | --- | --- |
| Requests per session | 11.1 | 6.3 |
| Tool calls per request | 1.36 | 1.68 |
| Input tokens per request | 22,735 | 14,446 |
| Context at the last request | 28,893 | 18,557 |
| Reading calls per session; bytes per reading call | 12.1; 3,846 | 8.1; 4,706 |
| Share of the input spent up to the first write | 0.61 | 0.62 |
| Writes; writes refused | 43; 17 | 34; 0 |
| Bytes written | 101,958 | 17,423 |
| Output tokens; of them not visible | 93,197; 61,522 | 35,596; 26,553 |

Input by what entered the context (`attribute.py`; bytes / 4, so about two thirds of the counted input is attributed in either arm):

| Item | `bmb` | `rust` |
| --- | --- | --- |
| Output of earlier turns (reasoning and the calls' arguments) | 544,039 | 81,160 |
| `overview` results (5 calls) | 464,550 | |
| Opening prompt and tool list, once per request | 430,551 | 201,763 |
| `slice` results (55) / `read_file` results (49) | 417,256 | 155,444 |
| `text` results (59) / `grep` results (37) | 283,574 | 399,200 |
| `status` results (3) | 109,696 | |

Of the 17 refused writes, 11 are the same refusal: `slice` shows a method without its `impl` block (`fn name(self: &mut T, ..)`), a write of that text is refused with E0310, and the definition is written a second time inside `impl T { }`. The request each of these adds costs about 8% of the BMB arm's tokens. A write that sent only the changed lines would save about 2% (`analyze.py`, `could_save_tokens`).
