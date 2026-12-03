# Trunk replay: supplementary rows with the fixed compiler (2026-12-03)

The registered run (`../registered-1/`) used a compiler in which three unsound reuses of the proof cache were later found and fixed (ADR-0174 of lang-bmb). These rows repeat four of its cells with the fixed compiler. They are not registered verdicts; they answer one question: does line 3 of the registered run (the cheapest BMB arm against the cheapest Rust arm) stand once the keys are sound?

- Compiler: lang-bmb `0cc69013`, release build, binary SHA-256 `e4dd4335…` (in every header).
- Harness: this repository at `4081e889`, the frozen `MANIFEST` unchanged.
- Cells: `body-heavy-1k` and `contract-heavy-1k` at W = 1 and W = 8, arms F, FQ, G, Q. Arm T and the pair set were not repeated.
- Machine: Intel Xeon at 2.10 GHz, 4 cores, for every row.
- `table.txt` is the output of `trunk.py table` over the four files, unedited.

## Result

| Cell | C_BMB / C_Rust, registered | C_BMB / C_Rust, fixed compiler |
| --- | ---: | ---: |
| body-heavy W = 1 | 0.374 | 0.370 |
| body-heavy W = 8 | 0.357 | 0.357 |
| contract-heavy W = 1 | 0.357 | 0.367 |
| contract-heavy W = 8 | 0.341 | 0.356 |

- Line 3 stands in all four cells: BMB cheaper, ratio 0.356 to 0.370, integration failures 0 on both sides.
- Offered, accepted, sent-back (and falsely sent-back), orphaned and skipped counts are equal to the registered run's in every arm of every cell.
- The ratio moved by −0.004 to +0.015. The fix widens keys, so a rise is the expected direction; one run per cell cannot separate a change of this size from run-to-run variation.

## Limits

- One run per cell, no repeat.
- Absolute CPU is not comparable with the registered run cell by cell: these rows ran while the machine was otherwise idle but on a later day, and the registered `contract-heavy-1k` W = 8 cell was itself split over two machines (its ratio of 0.341 is the least comparable of the four).
- The run was cut at a two-hour limit several times and continued by the same command; each continuation is a header line inside the file. The first eight minutes of `body-heavy-1k` W = 1 (468 rows) were set aside and the cell was started again from the beginning; those rows are not in this directory.
- The histories are generated (BCB), N = 1,000, as in the registered run.
