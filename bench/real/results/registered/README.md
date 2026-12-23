# The registered run: not finished

These are the rows of the registered replay (`../../REGISTRATION.md`) as they stood on 2026-12-23, 23:44 UTC (the first copy was made on 2026-12-22), copied while the run was still going, so that they are not lost with the machine that holds them. The run started on 2026-12-20.

**Nothing here is a result.** No table was made and no line of section 6 was judged. The rows so far cover the definitions, B1, B0 and the first part of the differential tests (Bd); the Rust replay and the proof-only replay have not started. The lines are judged once, on the complete rows, when the run ends.

One figure was seen before the end: while the rows were being counted for progress on 2026-12-22, the number of rows with `ok` was printed for each arm: 115 of the 119 B1 rows, 80 of the 81 B0 rows, and all 26 Bd rows, with the wall time of each Bd row. Which commits the other rows belong to, and whether they fall in the primary subset, was not looked at. Nothing of the run or of its registration was changed after that.

- `defs.jsonl`: the definitions of each commit (complete).
- `run.jsonl`: the rows of the arms (not complete).
- `carry.jsonl`: every start, stop and continuation of the run.
