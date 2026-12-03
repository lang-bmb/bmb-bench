# Trunk replay: the registered run (2026-12-02 to 2026-12-03)

The first registered run of the frozen harness (`MANIFEST`, this repository at `ca824aa`). Two BCB histories (`body-heavy-1k`, `contract-heavy-1k`, N = 1,000) at W = 1, 2, 4, 8, 16, arms T, F, FQ, G, Q, and the pair set. `table.txt` is the output of `trunk.py table` over the eleven files, unedited.

## Verdict lines

1. **H-TRUNK, first clause (no integration failure): not refuted.** T let in 0 failing commits over 10 cells, and 0 of the 46 pairs of the pair set whose merge fails the truth check. On the same pair set a text merge with build and tests (G) let in 45.
2. **H-TRUNK, second clause (the verdict is cheaper than the whole incremental gate): REFUTED in 10 of 10 cells.** C_T is 3.1 to 3.6 times C_F in every cell (for example body-heavy W = 1: 1,596.4 s against 507.2 s; proof only 1,116.3 s).
3. **The comparison of ADR-0154 (cheapest of T, F, FQ against the cheapest of G, Q): BMB cheaper in 10 of 10 cells**, C_BMB / C_Rust between 0.341 and 0.374, with integration failures 0 on both sides. The BMB arm is the merge queue FQ in nine cells and F at contract-heavy W = 1 (where a queue of one is the same thing).
   - 3a (the line as first registered, T alone, superseded before the freeze; not a verdict): T dearer in every cell, 1.13 to 11.4 times.
4. **Send-backs:** T sent back 127 commits, none of them falsely; 38 of the 151 text conflicts of G were false (0.252).
5. **Model layer:** not opened.

## What this does and does not show

- The cost advantage is the incremental gate and the definition-level merge, batched (F, FQ). The commutation verdict as a gate (T) is the dearest arm at every W. What T adds is line 1 and line 4: it sends back exactly the commits that conflict, where a text merge sends back a quarter falsely and, on the pair set, lets 45 of the 46 semantic conflicts onto the trunk (they build and pass the tests).
- Both sides' queues scale alike with W (FQ 506 s to 55 s, Q 1,364 s to 148 s on body-heavy), so the ratio stays near 0.35.
- The histories are generated (BCB), not written by a model or a person. N is 1,000 definitions; nothing here is measured at 10,000.

## Limits of this run

- **The compiler has a known unsound key.** Every row used one binary (SHA-256 `011ec226…`, built from lang-bmb `ce53503b`; later headers name `fe3871df`, a documentation-only commit checked out while the run went on). On 2026-12-02 three unsound reuses of the proof cache were found in that compiler and fixed afterwards (ADR-0174 of lang-bmb). The fix only widens keys, so F and FQ can only become dearer with it. Supplementary rows with the fixed compiler are to be added beside this run; they are not part of these verdicts.
- **Two machines.** The session's container was restarted on 2026-12-03 at 00:44 UTC. Rows up to row 1,151 of `contract-heavy-1k-w8.jsonl` are from an Intel Xeon at 2.10 GHz, the rest of that file and all of `contract-heavy-1k-w16.jsonl` from one at 2.30 GHz (each continuation writes a header line; the `machine` field shows it). Every commit runs all five arms on one machine, so the ratios within a cell are little affected; the absolute CPU of those two cells is not comparable with the others (they are about a fifth lower).
- **Stopped and continued.** The run was cut at a two-hour limit ten times and continued by the same command; each continuation is a header line inside the file.
- **One working-tree slip.** For about a minute during the first cell the lang-bmb working tree stood at an older commit. The harness uses its own copy of the compiler, and the binary's hash is the same in every header.
- One run per cell; no repeat. The band 0.9 to 1.1 of line 3 is BCB's host variation and no ratio is near it.
