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
- The proof gate and build with the same binary (`b1`, cache kept): see section 5 for how many of the 93 pass.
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

PILOT_B1_SECTION

## 6. Cost of the Rust side

PILOT_RUST_SECTION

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

**Recommendation: do not build the trunk arms on this history now.** The cumulative-cost measurement is feasible today; the trunk measurement needs either a longer post-port history or real concurrent branches (the range has no merge commit at all: nothing in it was written on a branch beside the trunk).

## 8. What this does to the design

1. **Fixed compiler, whole range, both sides pay only when their inputs change.** Feasible, and it is what `real.py run` does.
2. **Three subsets, reported together** (all rows; twins; after the port was complete), because the whole range mixes two different things: proving new code that the Rust side wrote earlier, and editing a finished program on both sides. Which subset is primary is the maintainer's decision; this report's view is that only the third is the measurement BCB imitates, and it has 11 commits a side.
3. **The Rust baseline is the crate's own granularity plus a floor**, not a test-selection tool (section 6 and the draft registration say why).
4. **The differential tests stay uncharged** unless the compiler-of-each-commit form is added as a second BMB arm.
5. **The trunk half waits.**

## Conditions

- `lang-bmb` at `b09093b000fe4311651be127f8ef5f1977dea248`; the fixed compiler is its release build (SHA-256 `485f3cae6053…`), Z3 4.15.4, LLVM 18.1.3, rustc and cargo 1.97.0.
- Machine: a cloud container, 4 CPUs, Intel(R) Xeon(R) Processor @ 2.30GHz, 15 GB.
- Sections 1 to 4 and 7 take no timing and were run while other jobs ran. The timed rows (sections 5 and 6) ran one arm at a time with nothing else on the machine; each row carries the load average.
- Not verified: the name matching of section 3 by hand; whether the 35.7 rows per definition is the "five times the generated trees" of the task statement (the generated trees were not read again); that a first-parent walk is the right history for commits that came in through merges (none of the 93 did).
