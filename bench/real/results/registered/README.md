# The registered run: not finished

These are the rows of the registered replay (`../../REGISTRATION.md`) as they stood on 2027-01-01, 02:31 UTC (the first copy was made on 2026-12-22), copied while the run was still going, so that they are not lost with the machine that holds them. The run started on 2026-12-20.

**Nothing here is a result.** No table was made and no line of section 6 was judged. The rows so far cover the definitions, B1, B0 and the first part of the differential tests (Bd); the Rust replay and the proof-only replay have not started. The lines are judged once, on the complete rows, when the run ends.

One figure was seen before the end: while the rows were being counted for progress on 2026-12-22, the number of rows with `ok` was printed for each arm: 115 of the 119 B1 rows, 80 of the 81 B0 rows, and all 26 Bd rows, with the wall time of each Bd row. Which commits the other rows belong to, and whether they fall in the primary subset, was not looked at. Nothing of the run or of its registration was changed after that.

A second look happened on 2027-01-01, 02:18 UTC: a search for the machine's name printed the CPU seconds found in `run.jsonl` as one sorted list, without the arm or the commit of any value. The Rust replay had not started. Nothing of the run or of its registration was changed after that.

The machine changed during the run (the `machine` field of the header rows): the processor is reported at 2.10 GHz up to the Bd row k=111, at 2.80 GHz for the Bd rows k=112 to k=143, and at 2.10 GHz again from k=144. One attempt at k=112 that was cut ran on a processor reported at 2.30 GHz. CPU seconds taken on different machines are not directly comparable, and the final report must say which rows were taken where.

- `defs.jsonl`: the definitions of each commit (complete).
- `run.jsonl`: the rows of the arms (not complete).
- `carry.jsonl`: every start, stop and continuation of the run.
