# Real-history replay: feasibility (measured 2026-12-03)

What was measured to decide whether the two measurements of `bench/bcb` and `bench/trunk` can be made on the history of `lang-bmb` itself, and what the answers do to the design. Every figure is from `real.py` on the files in `results/pilot-1/`; the conditions are at the end. Nothing here is a registered result.

## 1. The history is short and it is a port, not maintenance

The port started on 2026-11-14 (`df5b9abb`). Up to `b09093b0` (main on 2026-12-03) the first-parent chain has **281 commits; 93 change `selfhost/*.bmb`** (the chain is linear over them: `git log -- selfhost` and its first-parent form list the same 93).

| Commits of the range that change | Count |
| --- | --- |
| `selfhost/*.bmb` | 93 |
| `compiler/src` | 58 |
| the crate (`compiler/`, manifest, lock file, toolchain pin) | 78 |
| any path the Rust build or tests read (the crate, `lib/std`, `tests/`, `scripts/toolchain.env`) | 119 |
| **both `selfhost/*.bmb` and `compiler/src` (twins)** | **43** |
| `selfhost/*.bmb` and no `compiler/src` | 50 |
| either side's inputs (the rows of `history.jsonl`) | 138 |

What the two sides wrote in those commits is very unequal: the BMB side added 89,980 lines (5,105 removed), the Rust side changed 7,108 lines of `compiler/src` in all. The reason is the kind of history: until `48744ffb` (2026-11-27, row 119, "Port weaken, fix and the rest of the command line") each BMB commit ports a piece of the Rust compiler that already existed. **After the port was complete there are 18 rows: 11 change the port, 11 the crate, 8 are twins.**

So "the same two measurements on a real history" has, today, 93 BMB commits of which 82 build the port up, and 11 commits of the kind BCB's histories imitate (edits to a finished program).

## 2. One fixed compiler accepts every tree

The fear was that an old tree would not compile with today's compiler. It does not hold for this range:

- `bmb check` with the compiler of `b09093b0` accepts the `selfhost/` tree of **93 of 93** commits.
- The proof gate and build with the same binary (`b1`, cache kept) pass at **93 of 93** commits (section 5).
- The pins did not move inside the range: Z3 4.15.4, LLVM 18, Rust 1.97.0 at every commit (`scripts/toolchain.env` changed once, in a comment; `rust-toolchain.toml` not at all).

What a fixed compiler loses, plainly:

- **It is not what the project lived.** The proof cache's key holds a hash of the compiler's sources (`compiler/build.rs`), so in the real history each of the 58 commits that changed `compiler/src` threw the port's whole cache away. A fixed compiler replays the history as the user of a stable compiler would have had it. Arm `b0` (empty cache) is nearer to what was paid then.
- **The standard library is the fixed compiler's**, embedded in the binary, not the commit's `lib/std`. Changes to the library inside the range are not replayed on the BMB side (they are on the Rust side, where `lib/std` is an input of the build script).
- **The port's differential tests cannot run.** They compare the port with the Rust compiler *of the same commit*, byte for byte. Against a fixed compiler an old port would differ wherever the compiler's output changed since. So the fixed-compiler replay charges BMB for the proof gate and the build only.

The alternatives, and what each loses:

| Alternative | Viable? | Loses |
| --- | --- | --- |
| **One fixed compiler, every commit** (what the pilot does) | yes: 93 of 93 check | the three points above |
| The compiler of each commit (build `compiler/` at the commit, 48 s in release mode here, and prove the port with it) | yes, at about 58 extra release builds | the instrument changes at every twin: the cache is emptied 58 times, so the arm measures mostly cold proofs and the comparison becomes "cold proof against incremental cargo". It is the only form in which the differential tests can be charged |
| Only the suffix the current compiler accepts | not needed: the suffix is the whole range | nothing gained |
| Re-apply each commit's definition-level diff onto the current tree | not needed for acceptance; and not possible in general: 3,688 of the 4,415 definitions the history wrote were *added* (they are already in the current tree), so there is nothing to re-apply for most commits | would turn a real history into a constructed one |

## 3. Twins: a matching change on the Rust side

43 of the 93 BMB commits also change `compiler/src`. A twin is not always the same edit on both sides: in a twin the BMB side writes a median of 19 definitions and the Rust side a median of 4 functions (function-level cut of `bench/twin/index.py`). Matching by simple name, **32 of the 43 twins have at least one function name written on both sides**, and the median share of a twin's written BMB names that the Rust side wrote too is 0.06 (third quartile 0.40). The other 11 twins change the two sides in different places (a compiler fix the port did not need yet, or a port commit that needed a small change in the Rust compiler to expose something).

Name matching is crude (methods of different types with one name match; a renamed function does not) and was not checked by hand.

## 4. Definitions changed per commit

From `bmb reads` on every tree (`defs.jsonl`), the port's definitions only (the library's are constant under a fixed compiler):

| Per BMB commit | n | min | quartile | median | quartile | 90% | max | sum |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| definitions written (added + changed + removed), all 93 | 93 | 0 | 8 | 27 | 70 | 114 | 236 | 4,415 |
| ... added | 93 | 0 | 1 | 20 | 65 | 106 | 233 | 3,688 |
| ... changed | 93 | 0 | 2 | 3 | 8 | 17 | 67 | 615 |
| proof key changed without the definition being written | 93 | 0 | 0 | 12 | 62 | 169 | 665 | 5,263 |
| definitions written, the 43 twins | 43 | 1 | 5 | 19 | 76 | 115 | 205 | 1,877 |
| definitions written, the 11 commits after the port was complete | 11 | 1 | 7 | 19 | 43 | 44 | 67 | 259 |
| ... of them changed | 11 | 1 | 4 | 11 | 20 | 24 | 67 | 176 |
| ... key changed without being written | 11 | 0 | 0 | 36 | 223 | 258 | 329 | 1,273 |

- 28 of the 93 commits add more than 50 definitions; 31 add at most 5.
- **Types change in real work**: 61 commits add a type declaration and 39 change or remove one. The generated histories had none.
- The last tree has 3,576 definitions of the port (3,525 `fn`, 49 `spec fn`, 2 `proof fn`) and 501 types. A definition's key reads 35.7 rows on average (6.4 at the first commit, above 30 from row 26 on).
- A commit of the BCB histories wrote a handful of definitions and invalidated few others. Here the median commit after the port was complete writes 19 definitions and changes the key of 36 more that it did not write; the largest, 329.

## 5. Cost of the BMB side

All timed rows: compiler of `b09093b0`, cache kept between commits, one arm at a time on an otherwise idle machine, **one run per commit, a pilot**. `bmb` works in one process (CPU and wall agree within 2%).

**The gate and the build over the whole range (`b1`, 93 commits).** All 93 trees prove and build: **93 of 93**, no definition unverified at any commit.

| Subset | Commits | CPU s | Wall s |
| --- | --- | --- | --- |
| all port commits | 93 | 8,779 | 8,913 |
| twins | 43 | 4,021 | 4,074 |
| while the port was being written (to row 119) | 82 | 6,912 | 7,020 |
| after the port was complete | 11 | 1,867 | 1,892 |

Per commit: minimum 2.1 CPU s, quartiles 61 and 115, median 90, 90% 159, maximum 323 (row 121, the first after the port was complete: 345 definitions encoded, 329 keys changed that the commit did not write). 7,162 definitions were encoded over the 93 steps for a last tree of 3,611 (the library's included).

**One proof from scratch** (`b0`, empty cache, proof and build):

| Tree | Definitions verified | CPU s | Wall s |
| --- | --- | --- | --- |
| row 61 (29 files) | 1,779 | 326 | 340 |
| row 136, the last (60 files) | 3,611 | 881 | 917 |
| row 121, the proof alone (`bmb verify`, the warm-up of the proof-only replay) | | 700 | 731 |

**One incremental step.** After the port was complete the median step is 143 CPU s (126 to 323). It is not small against the cold 881 s, and the reason is a floor, not proof work:

| On the last tree, nothing changed | CPU s |
| --- | --- |
| `bmb check` (parse and type check) | 2.4 |
| `bmb verify`, kept cache, 0 definitions encoded (two runs: 50.1, 50.6) | 50 |
| `bmb build`, kept cache, 0 encoded, 446 definitions lowered again (the `--noop` row) | 130 |

So an incremental step on the finished port costs about 130 CPU s before any changed definition is proved: about 50 s to find that nothing needs proving and about 80 s of build. Of the 1,867 CPU s of the eleven commits after the port was complete, about 1,430 (11 x 130) are this floor. (The task statement mentions a compiler change expected to halve the warm no-change time; the pilot's compiler is `b09093b0` and whether that change is in it was not checked.)

**The proof alone on the slice** (`b1-verify.jsonl`, rows 122 to 125, its own cache warmed at row 121): 59, 69, 115 and 78 CPU s; 321 in all, against 571 for proof and build on the same four commits. The no-op of the proof-only replay at row 125: 58 CPU s.

**What the cache did.** At the last eleven commits a median of 19 definitions were encoded per step (0 to 345) out of about 3,600; the rest were reused.

**Cost of a full BMB run**, from the pilot itself: the whole `b1` arm is 2.5 hours (measured); a proof-only replay of the range is less than that; a cold proof at each of the 39 commits that change a type declaration is under 9.6 CPU hours (39 x 881 s as the upper bound; early trees are smaller).

## 6. Cost of the Rust side

**Sizing.** A slice of the commits after the port was complete (`rust.jsonl`, rows 122 to 125: the three commits in it that change the crate, after a warm-up on row 119). Debug profile, target directory kept, `--locked`.

| Row | `cargo build` CPU s (wall) | `cargo test --no-run` CPU s (wall) | `cargo test` CPU s (wall) | Tests passed / failed / ignored |
| --- | --- | --- | --- | --- |
| 119 (warm-up, empty target directory; in no sum) | 40.1 (37.2) | 78.8 (31.8) | 2,225.6 (1,677.4) | 398 / 0 / 1 |
| 122 | 4.7 (4.0) | 16.7 (6.7) | 2,244.5 (1,659.3) | 400 / 0 / 1 |
| 124 | 30.3 (16.5) | 32.0 (14.5) | 2,155.8 (1,587.3) | 400 / 0 / 1 |
| 125 | 22.1 (11.3) | 24.5 (10.2) | 2,072.8 (1,524.2) | 401 / 0 / 1 |
| sum of 122, 124, 125 | 57.2 | 73.2 | 6,473.1 | |

- **The test run is 98% of the Rust side's cost** (6,473 of 6,603 CPU s). An incremental build of the product and of the tests together is 21 to 62 CPU s per commit.
- The three commits build and pass in the replay environment (3 of 3). Nothing earlier in the range was built here, so whether old Rust trees build and pass today is **not known** beyond these four.
- **No selection finer than the crate was measured.** The workspace has one member (`compiler`) at every commit of the range, and each of its test executables links the whole crate, so cargo's own granularity selects every test whenever a source file of the crate changes. The accounts say what is charged: R1c (everything, at the commits that change the crate), Rbt (the two builds only, a floor under any selection of tests), Rb (`cargo build`).

**The slice, both sides** (`results/pilot-1/table.txt`; four commits, three of them change the crate; **a pilot, not a result**):

| | CPU s | Wall s |
| --- | --- | --- |
| B1 (proof and build, 4 commits) | 571 | 575 |
| ... the proof alone | 321 | 325 |
| ... the product build (the difference) | 250 | |
| R1c (3 commits) | 6,603 | 4,834 |
| ... product build / test build / test run | 57 / 73 / 6,473 | |
| B1 / R1c | **0.087** | 0.119 |
| B1 / Rbt (the two Rust builds, no test run) | **4.4** | |
| proof / (test build + test run), no product build on either side | 0.049 | |
| proof / test build | 4.4 | |

Read plainly: on this slice the BMB gate is about a twelfth of the cost of building and running the Rust tests, and more than four times the cost of the Rust builds without the test run. Which of the two the claim is about is the registration's question; the draft keeps both as lines and the pilot fails the second.

**Cost of the full Rust run**, extrapolated from the slice (the suite was probably smaller early in the range, so these are upper estimates, and nothing says the early trees build):

| Account | Commits | CPU hours | Wall hours |
| --- | --- | --- | --- |
| R1c, the whole range | 78 | about 48 | about 35 |
| R1, the whole range | 119 | about 73 | about 53 |
| R1c, after the port was complete | 11 | about 6.7 | about 4.9 |

A registered run of both sides on the whole range is therefore about two days of one 4-CPU machine with nothing else on it (Rust about 35 hours, B1 2.5, proof-only replay under 2.5, the cold audits under 10); on the commits after the port was complete alone, under a day. Charging the port's differential tests (compiler of each commit) is not sized.

## 7. Staleness: the trunk measurement has few rows to stand on

The trunk replay takes commit k as written against the tree W commits earlier. `real.py stale` asks whether the real commits allow that at all: the commit's change is cherry-picked as text onto the tree before the W preceding commits of its side (no proof; for BMB the result is then checked):

| | W = 1 | W = 2 | W = 4 | W = 8 |
| --- | --- | --- | --- | --- |
| BMB commits tried | 91 | 90 | 88 | 84 |
| ... the change applies as text | 38 | 21 | 17 | 12 |
| ... applies and `bmb check` accepts the tree | 30 | 17 | 14 | 9 |
| ... writes no definition the W commits before it wrote | 45 | 25 | 21 | 17 |
| Rust commits tried (the crate) | 76 | 75 | 73 | 69 |
| ... the change applies as text | 46 | 39 | 35 | 26 |

Two thirds of the port's commits cannot be moved back by even one commit: they are one line of work, each standing on the last. At W = 4 fourteen BMB commits are left that could be offered to a trunk as concurrent work, before any of them has been proved on its stale base. That is too few for the rates the trunk measurement reports (send-backs, false send-backs, integration failures), and the arms would in addition need a definition-level merge of real source text, which does not exist (the trunk harness merges generated plans).

Of the commits that apply as text and are then rejected by `bmb check` (8, 4, 3 and 3 at W = 1, 2, 4, 8), every one writes no definition that the skipped commits wrote: a write-overlap test would not have seen them. They are a commit using what its predecessor added, not concurrent work.

**Recommendation: do not build the trunk arms on this history now.** The cumulative-cost measurement is feasible today; the trunk measurement needs either a longer post-port history or real concurrent branches (the range has no merge commit at all: nothing in it was written on a branch beside the trunk).

## 8. What this does to the design

1. **Fixed compiler, whole range, both sides pay only when their inputs change.** Feasible, and it is what `real.py run` does.
2. **Three subsets, reported together** (all rows; twins; after the port was complete), because the whole range mixes two different things: proving new code that the Rust side wrote earlier, and editing a finished program on both sides. Which subset is primary is the maintainer's decision; this report's view is that only the third is the measurement BCB imitates, and it has 11 commits a side.
3. **The Rust baseline is the crate's own granularity plus a floor**, not a test-selection tool (section 6 and the draft registration say why). The pilot lands between the two: far below the tests, well above the builds.
4. **The differential tests stay uncharged** unless the compiler-of-each-commit form is added as a second BMB arm.
5. **The trunk half waits.**

## Conditions

- `lang-bmb` at `b09093b000fe4311651be127f8ef5f1977dea248`; the fixed compiler is its release build (SHA-256 `485f3cae6053…`), Z3 4.15.4, LLVM 18.1.3, rustc and cargo 1.97.0.
- Machine: a cloud container, 4 CPUs, Intel(R) Xeon(R) Processor @ 2.30GHz, 15 GB.
- Sections 1 to 4 and 7 take no timing and were run while other jobs ran. The timed rows (sections 5 and 6) ran one arm at a time with nothing else on the machine; each row carries the 1-minute load average at the moment it was written, which includes the row's own command (about 1 for `bmb`, above 1 for the test run).
- The `b1` replay was started four times (a first slice, two stops at the background time limit, one restart of the container); each start has a header line, and the first commit after a stop may have found partial work in the cache. The container kept its CPU model across the restart; whether it was the same host is not known.
- Not verified: whether old Rust trees (before row 119) build and pass their tests today; any repeat of a timed row (one run each); the name matching of section 3 by hand; whether the 35.7 rows per definition is the "five times the generated trees" of the task statement (the generated trees were not read again); that a first-parent walk is the right history for commits that came in through merges (none of the 93 did).
