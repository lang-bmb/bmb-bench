# pilot-1 (PILOT: not a registered run, not for claims)

Rows made on 2026-12-03 to show that the harness of `bench/real` works and to size a full run. The harness was not frozen and changed while these rows were made (each header line names the commit of this repository it ran from); every timed row is one run. Read with [`../../FEASIBILITY.md`](../../FEASIBILITY.md).

Conditions: `lang-bmb` at `b09093b000fe4311651be127f8ef5f1977dea248`; the fixed compiler is its release build (SHA-256 `485f3cae605340077e634df3c353843b369d39ea648c199505e3f3cef79204da`); Z3 4.15.4, LLVM 18.1.3, rustc and cargo 1.97.0; a cloud container, 4 CPUs, Intel(R) Xeon(R) Processor @ 2.30GHz, 15 GB. The container was restarted once during the `b1` replay.

| File | Contents | Timed? |
| --- | --- | --- |
| `defs.jsonl` | `real.py defs`: acceptance by `bmb check` and the definition-level diff of each of the 93 port commits; the function-level diff of the Rust side | no |
| `stale.jsonl` | `real.py stale`: each commit's change cherry-picked onto the tree 1, 2, 4, 8 commits earlier | no |
| `b1.jsonl` | arm `b1` (proof and build, kept cache) at all 93 port commits, and the no-op step on the last tree. Four starts | yes |
| `b0.jsonl` | arm `b0` (empty cache) at rows 136 and 61. The first start named row 60, which is not a port commit, and measured only 136 | yes |
| `rust.jsonl` | arm `rust` at the commits of rows 122 to 125 that change the crate (122, 124, 125), after a warm-up on row 119 | yes |
| `b1-verify.jsonl` | arm `b1` with `--gate verify` (the proof alone) on rows 122 to 125, its own cache warmed from nothing at row 121, and its no-op | yes |
| `noop-probe.txt` | on the last tree with the cache of `b1`: `bmb verify` twice and `bmb check` once, timed by hand with `wait4` (not through `real.py run`) | yes |
| `table.txt` | `real.py table b1.jsonl b0.jsonl rust.jsonl b1-verify.jsonl --history ../../history.jsonl --complete 119` | |

**The history file has changed since.** `../../history.jsonl` is now the registered one (to `80f9c705`, 184 rows); the pilot's (to `b09093b0`, 138 rows) is that file at the commit before the registration. Rows 0 to 134 are the same in both. The pilot's rows 135 to 137 (`2b3567e4`, `992b204b`, `439990bd`) are not on the registered first-parent chain: they reach `main` through the merge `4d3579c8`, whose first parent is the other branch, and in the registered file rows 135 to 137 are `38bd17b4`, `4d3579c8` and `060ce63b`. To rebuild `table.txt`, use the pilot's file.

The sums of `table.txt` are over the rows both sides cover (122 to 125): four port commits and three crate commits. That is far too few to judge anything; the ratios are there to show that the table works.
