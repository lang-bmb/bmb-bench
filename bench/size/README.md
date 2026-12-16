# Size and the first attempt

A count over the session records of earlier runs (`*.sessions`): of the executable definitions an agent wrote, how many passed the gate as first submitted, by the size of the definition. No model is called and no compiler is run; the verdicts are the ones the sessions recorded.

`first.py` holds the rules (what a submission is, where a definition's text ends, where its verdict is read, how the sizes are cut in five). `test_first.py` checks them on made texts and calls.

## Limits

- The task decides the size of a definition, so size and difficulty are mixed: this is an observation and does not support "forcing a size raises the pass rate".
- A submission the checker refuses has no row per definition; it is counted as having no verdict.
- The text is measured as submitted, not in the compiler's normal form: the compiler of each run is not kept.
- Sessions are not kept for every run, and `edit_ast` submissions (trees, not text) are left out.

## Result (2026-12-16, counted once)

Rows `results/first-2026-12-16.jsonl` (one per first submission), report `results/first-2026-12-16.summary.json`. 1,635 sessions; 437 have no submission and 94 submit only by `edit_ast`.

**Not measured.** Of 1,775 first submissions 1,012 (57.0%) have no verdict, above the registered line of 30%: 854 were in a submission the checker refused, 143 were written again before a verdict, 15 had none before the session ended. The registered reading is "could not measure", and the numbers below carry no verdict.

| Lines | Judged | Passed |
| --- | ---: | ---: |
| 6 to 8 | 219 | 182 (83.1%) |
| 9 to 11 | 88 | 72 (81.8%) |
| 12 to 15 | 168 | 122 (72.6%) |
| 16 to 19 | 189 | 162 (85.7%) |
| 20 to 52 | 99 | 81 (81.8%) |

The largest and the smallest part differ by 1.3 points and the parts do not move one way. By model the same holds (largest against smallest: 90.2% against 84.9% for one, 75.9% against 82.0% for the other). The 763 judged submissions are the ones whose whole submission the checker took: what was refused is not there, and a larger definition may be refused more often. That is the part this count cannot see.
