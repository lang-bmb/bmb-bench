# The registered run: not finished

These are the rows of the registered replay (`../../REGISTRATION.md`) as they stood on 2027-01-02, 16:36 UTC (the first copy was made on 2026-12-22), copied while the run was still going, so that they are not lost with the machine that holds them. The run started on 2026-12-20.

**Nothing here is a result.** No table was made and no line of section 6 was judged. The rows so far cover the definitions, B1, B0, the differential tests (Bd) and the first commits of the Rust replay; the proof-only replay has not started. The lines are judged once, on the complete rows, when the run ends.

One figure was seen before the end: while the rows were being counted for progress on 2026-12-22, the number of rows with `ok` was printed for each arm: 115 of the 119 B1 rows, 80 of the 81 B0 rows, and all 26 Bd rows, with the wall time of each Bd row. Which commits the other rows belong to, and whether they fall in the primary subset, was not looked at. Nothing of the run or of its registration was changed after that.

A second look happened on 2027-01-01, 02:18 UTC: a search for the machine's name printed the CPU seconds found in `run.jsonl` as one sorted list, without the arm or the commit of any value. The Rust replay had not started. Nothing of the run or of its registration was changed after that.

The machine changed during the run (the `machine` field of the header rows): the processor is reported at 2.10 GHz up to the Bd row k=111, at 2.80 GHz for the Bd rows k=112 to k=143, at 2.10 GHz again for k=144 to k=149, at 2.60 GHz for k=150 to k=152, and at 2.30 GHz from k=153 to the last Bd row and for the Rust rows so far. Some attempts that were cut ran on another processor than the finished row: two at k=112 (2.10 GHz and 2.30 GHz), one at k=144 at 2.80 GHz, two at k=150 at 2.10 GHz, and one at k=153 at 2.60 GHz. CPU seconds taken on different machines are not directly comparable, and the final report must say which rows were taken where.

- `defs.jsonl`: the definitions of each commit (complete).
- `run.jsonl`: the rows of the arms (not complete).
- `carry.jsonl`: every start, stop and continuation of the run.
