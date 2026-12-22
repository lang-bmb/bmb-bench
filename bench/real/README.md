# Real-history replay (registered 2026-12-20; the pilot is labelled as one)

**Status: registered.** [`REGISTRATION.md`](REGISTRATION.md) is the registered text (section 13 fixes the range, the compiler and the commands), and `MANIFEST` freezes the files the run reads with the compiler's hash. The registered run had not finished when this was written: its rows so far are kept in [`results/registered/`](results/registered/), unjudged, and no result is claimed from them. The pilot's figures (`results/pilot-1/`) were taken before the registration, with another compiler and a shorter range, and are not to be used for a claim. What was measured to decide the design is in [`FEASIBILITY.md`](FEASIBILITY.md).

BCB (`bench/bcb`) and the trunk replay (`bench/trunk`) ran on generated histories without structs or enums. This directory asks for the same two measurements on a history nobody generated: the git history of `lang-bmb` itself, where `selfhost/` (BMB) is a port of `compiler/` (Rust) and many commits change both.

| File | Contents |
| --- | --- |
| `real.py` | `survey` (the history as a file), `defs` (acceptance by the fixed compiler and the definition-level diff of every commit), `stale` (how much staleness the history admits), `run` (the cumulative-cost replay, arms `b1`, `b0`, `rust`), `table` |
| `test_real.py` | gate tests. The default group starts git and python only, on a small repository made in a temporary directory (a fixture of the bookkeeping, not measurement material); with `LANG_BMB` set it also checks that `history.jsonl` is what `survey` writes; `REAL_SLOW=1` replays the first commits of the real history through `b1` and continues the run |
| `history.jsonl` | the registered history: one row per first-parent commit of `lang-bmb` from `df5b9abb` (the commit that started the port) to `80f9c705` that changes an input of either side. Regenerated from the hashes in its first line; the commit subjects are not copied. The pilot's history ended at `b09093b0` |
| `FEASIBILITY.md` | the measured facts and the alternatives that were weighed |
| `REGISTRATION.md` | the registration; section 13 is the run |
| `MANIFEST` | the SHA-256 of every file the registered run reads and of its compiler; a run of `history.jsonl` that does not match it is refused |
| `carry.py` | the supervisor of a long run: starts the steps detached, notes each finished step, and continues from the first unfinished one after the process or the machine was stopped (`start`, `ensure`, `stop`, `resume`, `status`; a line of `carry.jsonl` for each event) |
| `results/pilot-1/` | the pilot's rows and tables, labelled as a pilot |

```
export LANG_BMB=/path/to/lang-bmb BMB=$LANG_BMB/target/release/bmb
python3 bench/real/real.py survey --out H.jsonl [--first HASH --last HASH]
python3 bench/real/real.py defs H.jsonl --work W --out D.jsonl
python3 bench/real/real.py stale H.jsonl D.jsonl --work W --out S.jsonl
python3 bench/real/real.py run H.jsonl --work W --out R.jsonl --arms b1 --noop      # the same command continues a stopped run
python3 bench/real/real.py run H.jsonl --work W --out R.jsonl --arms rust --from 119
python3 bench/real/real.py run H.jsonl --work W --out R.jsonl --arms b0 --b0-at 60,137
python3 bench/real/real.py run H.jsonl --work W2 --out P.jsonl --arms b1 --gate verify      # the proof alone
python3 bench/real/real.py table R.jsonl P.jsonl --history H.jsonl --complete 119
python3 bench/real/test_real.py
```

## What is replayed

- **The history.** The first-parent chain of `lang-bmb` between two hashes. A commit is a row when it changes `selfhost/*.bmb` (the BMB side's input) or a path the Rust side's build or tests read (`RUST_INPUTS` of `real.py`: the crate, the workspace manifest and lock file, the pinned toolchain, `lib/std`, which the build script embeds, and `tests/`, which the crate's tests and examples read). A row says which. A **twin** is a commit that changes `selfhost/*.bmb` and `compiler/src`.
- **One fixed compiler.** Every BMB tree of the history is proved and built by one binary (copied to `W/bin/bmb` at the first run), not by the compiler of its own commit. The standard library is embedded in that binary, so every tree is checked against today's library. `FEASIBILITY.md` says what this keeps and what it loses.
- **Each side pays only when its inputs change.** A commit that leaves a side's inputs byte-identical costs that side nothing. Both sides get this rule.

## Arms

| Arm | At a commit that changes its inputs | Kept between commits |
| --- | --- | --- |
| `b1` | `bmb build --cache C --stats S selfhost/*.bmb -o EXE`: the proof gate and the build in one command, as arm B1 of BCB (`--gate verify`: the proof alone) | the cache directory `C` |
| `b0` | the same command with an empty cache, at the commits `--b0-at` names | nothing |
| `rust` | `cargo build`, `cargo test --no-run`, `cargo test` (debug profile, as the product's gate runs them), each timed, in a checkout of the commit | the cargo target directory |

One replay of `rust` serves four accounts (`table`):

| Account | What it charges | Reading |
| --- | --- | --- |
| R1 | the three commands at every commit that changes a Rust input | every test whenever anything the tests could read changed |
| R1c | the three commands at the commits that change the crate itself | the selection cargo's own granularity gives: all test executables link the crate. The verdict lines use this one, the cheaper of the two for Rust |
| Rbt | the two builds, no test run | a floor: no selection of tests costs less than compiling |
| Rb | `cargo build` alone | the build of the product, without its tests |

Rbt, Rb and the two further components `table` prints (Rtb, the test build; Rtr, the test run) are summed over the commits that change the crate, as R1c. A second `b1` replay with `--gate verify` (its own `--work` directory, so its own cache) is the account B1p, the proof alone; with it `table` prints the cost by component and the ratios without the product build.

A slice that does not start at the first commit warms up on the commit before it (`"initial": true`; not in any sum). `--noop` runs `b1` once more on the last tree, unchanged (`"noop": true`; not in any sum).

## Rows

One header line per start of a run (machine, load average, toolchain, this repository's commit, the compiler's hash and commit, the history's hash, `"registered": false`), then one line per commit and arm: `arm`, `k`, `commit`, `ok`, `cpu`, `wall` (seconds; CPU is user + sys of the command and everything it waited for, `wait4`, as in BCB), `load` (the 1-minute load average when the row was written). `b1` and `b0` add `exit`, `status` (definitions per status), `stats` (what the caches did, the compiler's `--stats` line), and for a failing gate the first definitions not verified. `rust` adds `cost` (`[CPU, wall, exit code]` per command), `passed`, `failed`, `ignored`, `rustc`, and the first failing tests.

A failing gate is a result, not an error: the row says so and the replay goes on (the cache keeps what was proved; the target directory what was built).

## Guards

- A run refuses to start when the 1-minute load average is above 0.7 (`--allow-load` for a run that is not a measurement; the header records it). The load is in every row.
- The compiler is the copy in `W/bin/bmb`; the `lang-bmb` checkout is only read (the arms work in clones under `W`).
- Rows are written and synced one by one. The same command continues a stopped run: a cut line is dropped, measured commits are skipped, and the continuation writes its own header line. The first commit after a continuation can find partial work of the interrupted moment in the cache or the target directory (as in BCB).

## What is not here

- **The trunk arms (T, F, FQ, G, Q) on the real history are not implemented.** `stale` measures only whether the history admits staleness at all (whether a commit applies as text to the tree W commits earlier, and whether it then checks). The draft registration says what the trunk measurement would be and why it was not built first.
- **No Rust test selection finer than the crate.** R1c is cargo's granularity and Rbt is a floor under every finer selection; an arm that selects tests by coverage is a proposal in the draft, not code.
- **The port's differential tests were not charged to BMB in the pilot.** They compare the port with the Rust compiler of the same commit, so a fixed compiler cannot run them. Arm `bd` of `real.py` now runs them with each commit's own compiler (`REGISTRATION.md` section 4, decision C); it has been tried on the first commits of the range only, and no figure of it is reported.
