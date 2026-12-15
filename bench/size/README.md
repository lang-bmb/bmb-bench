# Size and the first attempt

A count over the session records of earlier runs (`*.sessions`): of the executable definitions an agent wrote, how many passed the gate as first submitted, by the size of the definition. No model is called and no compiler is run; the verdicts are the ones the sessions recorded.

`first.py` holds the rules (what a submission is, where a definition's text ends, where its verdict is read, how the sizes are cut in five). `test_first.py` checks them on made texts and calls.

## Limits

- The task decides the size of a definition, so size and difficulty are mixed: this is an observation and does not support "forcing a size raises the pass rate".
- A submission the checker refuses has no row per definition; it is counted as having no verdict.
- The text is measured as submitted, not in the compiler's normal form: the compiler of each run is not kept.
- Sessions are not kept for every run, and `edit_ast` submissions (trees, not text) are left out.
