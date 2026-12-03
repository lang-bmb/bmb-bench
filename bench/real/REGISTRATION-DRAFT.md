# Real-history replay: registration (DRAFT, not approved)

**This is a draft for the maintainer. Nothing is registered until it is approved, the inputs below are frozen by hash, and the harness has a `MANIFEST`. It was written knowing the pilot's figures (`results/pilot-1/`); section 10 says which choices were made after seeing them.**

## 1. The claim, in one line

> Over the frozen range of `lang-bmb`'s own history, checking every commit of the BMB port with the incremental proof gate and build costs less cumulative CPU than checking every commit of the Rust compiler with build and tests, and a BMB trunk lets in no commit that a full check of its tree rejects.

The first half is the BCB measurement on a real history (sections 3 to 7). The second half is the trunk replay on a real history (section 8); it is drafted but its arms are not built, and it should be registered separately once the first half has run.

## 2. Nearest prior work, and what differs

Only the existence of these three was checked (title, venue, DOI). **None of the texts was read for this draft**; the one-line descriptions are from general knowledge of the papers and must be checked against the texts before anything here is published as a comparison.

| Work | Read? | What it is (to be checked) | What differs here |
| --- | --- | --- | --- |
| Leino and Wüstholz, "Fine-grained Caching of Verification Results", CAV 2015, doi:10.1007/978-3-319-21690-4_22 | not read | caching of verification results between runs of a verifier at a grain finer than the whole program, so that an edit re-verifies only what it can affect | the nearest to arm `b1`. Here the cache is not the object of study but one side of a comparison against a test-based workflow in another language, over a recorded history with a cost total, and with a refutation line |
| Gligoric, Eloussi and Marinov, "Practical Regression Test Selection with Dynamic File Dependencies" (Ekstazi), ISSTA 2015, doi:10.1145/2771783.2771784 | not read | regression test selection by the files each test was seen to depend on, evaluated on the histories of open-source projects, counting the selection's own cost | the nearest to the Rust baseline, and the source of the method "replay a real history and add up the cost of checking each revision". Here the selection of the Rust side is at the grain of the crate (section 4 says why, and what floor is reported under any finer selection); no tool of that paper is run |
| Sousa, Dillig and Lahiri, "Verified three-way program merge", OOPSLA 2018, doi:10.1145/3276535 | not read | verification that a three-way merge has no semantic conflict | the nearest to the trunk half (section 8). Here a merge is not verified for conflict freedom as such: the merged tree is put through the same gate as every commit, and what is counted is what each trunk lets in and what it costs |

Nothing else is cited. If the maintainer knows of a measurement of cumulative verification cost against cumulative test cost on one recorded history of twin code bases, it belongs in this table; this draft knows of none and did not search for one.

## 3. Frozen inputs

| Input | Value in the pilot | To fix at registration |
| --- | --- | --- |
| Repository | `https://github.com/lang-bmb/lang-bmb`, first-parent chain | the same |
| First commit | `df5b9abb5bc4f9db9b2f837af323a2eac2b5a444` (the commit that started the port) | **decision A** (section 9): this, or the commit that completed the port |
| Last commit | `b09093b000fe4311651be127f8ef5f1977dea248` (main when the pilot was made) | a hash chosen by the maintainer **before** the run; see decision A for a last commit that does not exist yet |
| History file | `bench/real/history.jsonl` (`real.py survey`; its SHA-256 goes into `MANIFEST`) | regenerated from the two hashes and compared |
| Compiler | one binary for every tree, built from `lang-bmb` at the last commit (pilot: `b09093b0`, release profile); its SHA-256 is in every header | **decision B**: the commit of the fixed compiler. The change that is expected to halve the warm no-change time is not in the pilot's compiler |
| Solver, back end, Rust | Z3 4.15.4, LLVM 18, rustc and cargo 1.97.0 (the pins of `scripts/toolchain.env` and `rust-toolchain.toml`, which do not change inside the pilot's range) | as pinned at the last commit |
| Harness | `real.py`, `test_real.py`, not frozen | `MANIFEST` with their SHA-256; a header says `harness: frozen` |

## 4. Arms, and whether the Rust baseline is fair

**BMB.**

- **B1** (the arm the claim is about): at every commit that changes `selfhost/*.bmb`, `bmb build --cache C --stats S selfhost/*.bmb -o EXE` with the cache kept from the commit before. The proof gate and the build are one command, as in BCB.
- **B0** (reported, judges nothing): the same command from an empty cache at sampled commits. It shows what the cache saves and what a cache loss costs.

**Rust.** At every commit that changes the crate (`compiler/`, the workspace manifest and lock file, the pinned toolchain): `cargo build`, `cargo test --no-run`, `cargo test`, debug profile, in a checkout of the commit with the target directory kept from the commit before.

- **R1c** (the baseline of line 1): all three commands at those commits. Its test selection is: *every test of the crate when the crate changed, none otherwise*.
- **Rbt** (the baseline of line 2): the two builds and no test run. No selection of tests, however exact, costs less: whatever is selected has to be compiled first.
- R1 (the three commands also at commits that change only files the tests read) and Rb (`cargo build` alone) are printed beside them and judge nothing.

Why R1c is not a strawman, and where it could still be one:

1. It is not "run everything at every commit". A commit that does not change the crate costs Rust nothing, and the build is cargo's incremental build on a kept target directory, never a clean one. Both are the same allowances B1 gets (no cost for unchanged inputs; a kept cache).
2. It is the selection the Rust tool chain gives without further tooling. The compiler is one crate; each of its test executables (the files of `compiler/tests`, the unit tests, the doc tests) links the whole crate, so any selection at the grain of what is compiled (cargo's fingerprints, a build system's targets, a file-dependency selection whose "files" are compiled artefacts) selects every test whenever a source file of the crate changes. This is a statement about this crate's layout, checked by reading `compiler/Cargo.toml` and the test directory, not about Rust in general.
3. A finer selection exists in principle: record with coverage instrumentation which functions each test executes and select the tests that executed a changed function. This draft does **not** build it. Instead line 2 compares B1 with Rbt, which is cheaper than any such arm could be (it runs no test at all and does not pay for the instrumentation). So the result has three possible readings, all fixed here: BMB dearer than R1c (the claim is refuted outright); BMB cheaper than Rbt (the claim holds whatever tests Rust selects); in between (the claim holds against crate-level selection only, and whether it holds against a finer one is **not decided by this measurement**). The pilot suggests which of the three to expect; see section 10.
4. Where it could still be unfair to Rust: the tests run the debug build of the compiler (the product's gate does; an optimized test profile would be cheaper to run and dearer to build), and the suite contains the product's soundness and fuzz tests, whose cost has little to do with the size of a change. Where it could be unfair to BMB: section 6, "the two checks do not establish the same thing".

**What is not charged to BMB and why that matters.** In BCB the BMB side was charged for its remaining tests. The port's remaining tests are its differential tests (`scripts/difftest.py`, `tests/port/cases.json`): each case runs the Rust compiler and the port built from the same commit and compares their output byte for byte. They need the Rust compiler *of that commit* as their reference, so they cannot run against one fixed compiler, and B1 as drafted does not include them. **Decision C** (section 9) is whether the registered run charges them (it can: build the commit's own Rust compiler from the Rust arm's target directory and run that commit's cases with it), and until it does, the claim must be worded as "proof gate and build", not "the BMB side's whole check".

## 5. Metrics

- **Cost**: CPU seconds, user + sys of each command and everything it waited for (`wait4`), as in BCB. Wall seconds are reported beside every CPU figure and judge nothing (the BMB command is one process; cargo and the test runner use every core).
- **Cumulative cost** of an account: the sum over the rows of the subset. Warm-up rows and no-op rows are in no sum.
- **Subsets**, each printed, one of them primary (decision A): (i) every commit of the range; (ii) twins, the commits that change `selfhost/*.bmb` and `compiler/src` together; (iii) the commits after the port was complete (after `48744ffb`, "Port weaken, fix and the rest of the command line"), where both sides are the same program.
- **Gate outcome per commit**: whether the fixed compiler proves and builds the tree; whether the Rust tree builds and passes its tests in the replay environment.

## 6. What a result can and cannot refute

Lines, each evaluated on the primary subset, with the others printed and labelled secondary:

1. **Cost against crate-level selection.** Refuted if cumulative `C_B1 >= C_R1c`. If the ratio is between 0.9 and 1.1 the line cannot be judged (host variation; the band of BCB, `bench/bcb/results/inf19/`, applied to both sides alike).
2. **Cost against any selection.** Holds only if `C_B1 < C_Rbt` outside the same band. If `C_Rbt <= C_B1 < C_R1c`, the report says: cheaper than crate-level selection, not shown against a finer one.
3. **The instrument.** If the fixed compiler fails the gate on more than 5% of the BMB commits of the primary subset, the run is reported as *not a measurement of the history* (the trees are not the ones that were accepted when written) and lines 1 and 2 are not judged. The same rule for Rust: more than 5% of its commits failing to build or to pass their tests in the replay environment.
4. **The cache is what makes it so.** Printed, not a refutation of the claim: `C_B0` at the sampled commits against `C_B1` there. If B1 at a commit is not cheaper than B0 at the same commit, the row is listed.

**The two checks do not establish the same thing, and no line above says they do.** BCB showed on its generated trees that the Rust tests kill the mutants that break a contract. Nothing of the kind is shown here: the port's contracts are mostly absence of run-time errors and stated properties of some functions; the Rust tests check behaviour. A result "B1 is cheaper" is a result about the cost of two gates that the same project chose for the two sides, not about equal assurance.

## 7. What is reported whatever the outcome

Every row, including failing gates and failing tests, with their first failing names; the three subsets; the four Rust accounts; B0 at its samples; the cost of B1 on an unchanged tree; the distribution of definitions written per commit and of keys that changed without being written; the machine of every start of the run, its load, and every continuation; every deviation from this text; the pilot's figures beside the registered ones.

## 8. The trunk half (drafted; arms not built)

On the real history the trunk replay would be: commit k, taken as written against the tree W commits of its side earlier, is cherry-picked onto that tree and offered to a trunk that has moved on.

- **Arms** as in `bench/trunk`: F (definition-level merge, whole incremental gate), FQ (the same as a queue), T (by verdict), G (`git merge-file` per file, build and tests), Q (the same as a queue).
- **An integration failure** is a commit that an arm let onto its trunk and whose tree fails the truth check: for BMB the gate from an empty cache (B0) on the merged tree; for Rust `cargo build` and the whole `cargo test` on the merged tree. The truth check is outside every arm and charged to none.
- **Refutation lines** as registered for `bench/trunk` (no integration failure of the BMB arm; the cheapest BMB arm against the cheapest Rust arm with the 0.9 to 1.1 band).
- **Why it is not built yet.** `real.py stale` measures the precondition: how many commits of the real history can be taken as written earlier at all. The figures are in `FEASIBILITY.md`; they decide whether this half has enough rows to be worth registering (decision D).
- What it needs that does not exist: a definition-level merge of two real BMB trees (the trunk harness merges generated plans, not source text), and a Rust truth check that costs one full test run per distinct merged tree.

## 9. Open decisions for the maintainer

- **A. The range and the primary subset.** The whole port (first commit `df5b9abb`), or only the commits after the port was complete (`48744ffb`), where both sides are one program but, today, few commits exist. A third option keeps the measurement honest and gives it power: register now with the first commit fixed and the last commit defined as "main on a date in the future"; the cost is that the history is then written by people who know it will be measured.
- **B. The fixed compiler's commit**, and whether the change that halves the warm no-change time is in it.
- **C. Whether B1 is charged for the port's differential tests** (section 4).
- **D. Whether the trunk half is built**, given the staleness figures.
- **E. Whether a coverage-based Rust arm is built**, which only matters if the registered result lands between Rbt and R1c.
- **F. The 5% rule of line 3** and the 0.9 to 1.1 band: both are proposals.

## 10. Known threats

- **One code base, one project.** The history is the port of one compiler by the project that makes the compiler. Nothing generalises from it without a second history.
- **The compiler under test is the subject.** The proof cache, its keys and their cost were developed with this port as their main workload; the last commits of the range are changes to the proof key made because of this port's proof cost. A fixed compiler from the end of the range replays the early history with machinery that was tuned on it.
- **The shape of the history.** Most BMB commits of the range port existing Rust code in bulk: they add hundreds of definitions that must be proved for the first time, while the Rust side, written earlier, changes little or nothing in the same commit. Such a commit measures "prove new code" against "nothing", not an edit on both sides. Subsets (ii) and (iii) exist for this reason.
- **Unequal programs before the port was complete.** At an early commit the BMB side is a part of the compiler and the Rust side all of it with its whole test suite.
- **A fixed compiler is not what happened.** When these commits were written, a change to the compiler invalidated the port's whole proof cache (the cache key holds a hash of the compiler's sources), so the project re-proved the port from nothing at many of these commits. B1 with a fixed compiler measures the history as a user of a stable compiler would have lived it; B0 is closer to what the project paid. The standard library is the fixed compiler's, not the commit's.
- **Checks of unequal strength** (section 6) and **differential tests not charged** (section 4).
- **Solver time varies.** One run per commit; no repeat. A proof that passes within the resource limit on one run can be slower on another; rows near a limit are not identified.
- **The host.** A cloud container; the pilot's machine is named in its rows. A registered run that is cut and continued on another machine must say so, as the trunk run did.
- **Choices made after seeing pilot figures.** The R1c account (charging Rust only at commits that change the crate, not at commits that change only files its tests read) and line 2 (the floor Rbt in place of a coverage-based arm) were both chosen after the first sizing of the Rust suite. R1c lowers the Rust side's cost and line 2 raises the bar for BMB; neither moves the result toward BMB. The 5% rule was written before any gate outcome was known.
