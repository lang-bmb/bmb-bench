# Real-history replay: registration (DRAFT, not registered; its open decisions were made on 2026-12-04)

**This is a draft for the maintainer. Nothing is registered until it is approved, the inputs below are frozen by hash, and the harness has a `MANIFEST`. It was written knowing the pilot's figures (`results/pilot-1/`); section 10 says which choices were made after seeing them. Section 11 answers, point by point, an outside review of the generated-history results that was passed on while the pilot ran.**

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
| First commit | `df5b9abb5bc4f9db9b2f837af323a2eac2b5a444` (the commit that started the port) | the same (decision A) |
| Last commit | `b09093b000fe4311651be127f8ef5f1977dea248` (main when the pilot was made) | the last first-parent commit of `lang-bmb`'s main before 2026-12-18 00:00 UTC (decision A). It does not exist when this is written; its hash goes into the registration when it does |
| History file | `bench/real/history.jsonl` (`real.py survey`; its SHA-256 goes into `MANIFEST`) | regenerated from the two hashes and compared |
| Compiler | one binary for every tree, release profile; its SHA-256 is in every header (pilot: `b09093b0`) | built from the last commit of the range (decision B). The change that removed the repeated work of a warm run is in it, so the registered figures are not compared with the pilot's |
| Solver, back end, Rust | Z3 4.15.4, LLVM 18, rustc and cargo 1.97.0 (the pins of `scripts/toolchain.env` and `rust-toolchain.toml`, which do not change inside the pilot's range) | as pinned at the last commit |
| Harness | `real.py`, `test_real.py`, not frozen | `MANIFEST` with their SHA-256; a header says `harness: frozen` |

## 4. Arms, and whether the Rust baseline is fair

**BMB.**

- **B1** (the arm the claim is about): at every commit that changes `selfhost/*.bmb`, `bmb build --cache C --stats S selfhost/*.bmb -o EXE` with the cache kept from the commit before. The proof gate and the build are one command, as in BCB.
- **B1p** (the proof alone; the BMB side of line 3): a second replay with `bmb verify --cache C --stats S selfhost/*.bmb`, its own kept cache, no product build. It exists so that the cost can be split by component (section 5) and compared without either side's product build.
- **Bd** (the output oracle, decision C): at every commit that changes `selfhost/*.bmb`, in a checkout of that commit whose `target/` is kept from the commit before: `cargo build` (that commit's own Rust compiler, the reference the cases compare with), then that commit's `scripts/difftest.py run tests/port/cases.json`. The two are timed apart and only the second is Bd: the reference build is the cost of having a Rust compiler, which the Rust side pays in its own arm. Bd is charged as the commit's script runs: it includes building the programs its cases run with the commit's compiler, the port among them, proved again by a compiler that is not the fixed one. That charges BMB more than the cases' runs cost and is not reduced. At a commit before the tests existed Bd is zero. Lines 1 to 3 are judged with Bd added to the BMB side; the figures without it are printed beside them.
- **B0** (judges no cost line): the same command as B1 from an empty cache. At sampled commits it shows what the cache saves and what a cache loss costs. **At every commit that adds, changes or removes a type declaration it is also the reuse audit of line 5** (section 6).

**Rust.** At every commit that changes the crate (`compiler/`, the workspace manifest and lock file, the pinned toolchain): `cargo build`, `cargo test --no-run`, `cargo test`, debug profile, in a checkout of the commit with the target directory kept from the commit before.

- **R1c** (the baseline of line 1): all three commands at those commits. Its test selection is: *every test of the crate when the crate changed, none otherwise*.
- **Rbt** (the baseline of line 2): the two builds and no test run. No selection of tests, however exact, costs less: whatever is selected has to be compiled first.
- R1 (the three commands also at commits that change only files the tests read) and Rb (`cargo build` alone) are printed beside them and judge nothing.
- **No arm splits the Rust compiler into several crates.** The workspace has one member (`compiler`) at every commit of the range and its manifest list does not change in it. A several-crate Rust side would have to be made for this measurement, at each of the 78 commits that change the crate, by a split nobody on the project wrote; that is constructed material, and this measurement's rule is that the history is real. What is given in its place: the cost by component, the ratios without the product build (line 3), and the floors Rbt and Rb, with the pilot's sizes of what a split could save (section 11, point 4). Whether a constructed several-crate arm is added, labelled as constructed, is **decision G**.

Why R1c is not a strawman, and where it could still be one:

1. It is not "run everything at every commit". A commit that does not change the crate costs Rust nothing, and the build is cargo's incremental build on a kept target directory, never a clean one. Both are the same allowances B1 gets (no cost for unchanged inputs; a kept cache).
2. It is the selection the Rust tool chain gives without further tooling. The compiler is one crate; each of its test executables (the files of `compiler/tests`, the unit tests, the doc tests) links the whole crate, so any selection at the grain of what is compiled (cargo's fingerprints, a build system's targets, a file-dependency selection whose "files" are compiled artefacts) selects every test whenever a source file of the crate changes. This is a statement about this crate's layout, checked by reading `compiler/Cargo.toml` and the test directory, not about Rust in general.
3. A finer selection exists in principle: record with coverage instrumentation which functions each test executes and select the tests that executed a changed function. This draft does **not** build it. Instead line 2 compares B1 with Rbt, which is cheaper than any such arm could be (it runs no test at all and does not pay for the instrumentation). So the result has three possible readings, all fixed here: BMB dearer than R1c (the claim is refuted outright); BMB cheaper than Rbt (the claim holds whatever tests Rust selects); in between (the claim holds against crate-level selection only, and whether it holds against a finer one is **not decided by this measurement**). The pilot suggests which of the three to expect; see section 10.
4. Where it could still be unfair to Rust: the tests run the debug build of the compiler (the product's gate does; an optimized test profile would be cheaper to run and dearer to build), and the suite contains the product's soundness and fuzz tests, whose cost has little to do with the size of a change. Where it could be unfair to BMB: section 6, "the two checks do not establish the same thing".

**The BMB side's remaining tests are charged (decision C).** In BCB the BMB side was charged for its remaining tests. The port's remaining tests are its differential tests (`scripts/difftest.py`, `tests/port/cases.json`): each case runs the Rust compiler and the port built from the same commit and compares their output byte for byte. They need the Rust compiler *of that commit* as their reference, so they cannot run against one fixed compiler; arm Bd runs them with it. With Bd in the sums the BMB side is charged for a proof gate, a build and an output comparison, and the claim may be worded as "the port's gate"; a figure without Bd must be worded as "proof gate and build". What Bd does not make equal is the strength of the two sides' checks (section 6).

## 5. Metrics

- **Cost**: CPU seconds, user + sys of each command and everything it waited for (`wait4`), as in BCB. Wall seconds are reported beside every CPU figure and judge nothing (the BMB command is one process; cargo and the test runner use every core).
- **Cumulative cost** of an account: the sum over the rows of the subset. Warm-up rows and no-op rows are in no sum.
- **Subsets**, each printed; **(iii) is primary** (decision A) and (i) and (ii) are labelled secondary: (i) every commit of the range; (ii) twins, the commits that change `selfhost/*.bmb` and `compiler/src` together; (iii) the commits after the port was complete (after `48744ffb`, "Port weaken, fix and the rest of the command line"), where both sides are the same program.
- **Cost by component**, per subset: BMB proof (B1p), BMB product build (B1 less B1p over the commits both replays measured), Rust product build (`cargo build`), Rust test build (`cargo test --no-run`), Rust test run (`cargo test`). Beside them: the differential tests (Bd) and, not charged, the reference builds they needed. Each ratio of section 6 is printed with and without the product builds, and with and without Bd.
- **Gate outcome per commit**: whether the fixed compiler proves and builds the tree; whether the Rust tree builds and passes its tests in the replay environment.
- **Per-definition status of B1 and B0** at the audited commits (line 5): every row of the two arms lists the definitions that are not verified, and `real.py table` compares the lists (`reuse_audit`). The audited commits are those whose row of `real.py defs` adds, changes or removes a type declaration (`--b0-at types:DEFS.jsonl`).

## 6. What a result can and cannot refute

Each line names the outcome that refutes it. None follows from a gate of the harness: the harness has no equivalence gate between the two sides (it cannot have one: the two sides are different programs with different checks), so no line holds by construction. Each is evaluated on the primary subset, with the others printed and labelled secondary. A ratio between 0.9 and 1.1 cannot be judged (host variation; the band of BCB, `bench/bcb/results/inf19/`, applied to both sides alike).

| Line | Statement | The outcome that refutes it | Can it fail? What the pilot saw (not a result) |
| --- | --- | --- | --- |
| 1 | B1 with the differential tests costs less cumulative CPU than R1c (crate-level selection) | `(C_B1 + C_Bd) / C_R1c > 1.1` | It can: the cost of B1 at a commit has a floor that does not depend on the change (130 CPU s on the last tree with nothing to prove), so a history of many small port commits against a cheap test suite fails it. On this history it is unlikely to: pilot ratio 0.087 on four commits |
| 2 | B1 with the differential tests costs less than Rbt (the two Rust builds, no test run): the claim then holds whatever tests Rust selects | `(C_B1 + C_Bd) / C_Rbt > 1.1` | **The pilot fails it**: ratio 4.4 on four commits. If the registered run agrees, the report says in these words: *cheaper than crate-level test selection; dearer than the Rust builds alone; not shown against a finer test selection* |
| 3 | Without either product build: the proof (B1p) and the differential tests cost less than the Rust test build plus test run at the commits that change the crate | `(C_B1p + C_Bd) / (C_test build + C_test run) > 1.1`. Printed beside it, judging nothing: `C_B1p / C_test build` | It can, for the reason of line 1. Pilot: 0.049 on the slice; and the proof against the test build alone, 4.4 |
| 4 | The replay is a measurement of the history | the fixed compiler fails the gate on more than 5% of the BMB commits of the primary subset, or more than 5% of the Rust commits fail to build or to pass their tests in the replay environment. Then lines 1 to 3 are not judged and the run is reported as *not a measurement of the history* | It can. Pilot: 0 of 93 BMB commits fail; 0 of 3 Rust commits |
| 5 | The kept cache never accepts what a proof from nothing rejects, at the commits that edit type declarations | at any audited commit, a definition whose status under B1 is verified and under B0 (empty cache, same tree, same compiler) is anything else; or a tree B1 passes and B0 fails. One such definition refutes the line and is listed by name | It can only where a tree of the history holds a definition that does not verify. **On a history of accepted trees that may be nowhere**: see the limit below |
| 6 | The cache is what makes B1 cheap (printed; refutes nothing about the claim) | a sampled commit where B1 is not cheaper than B0 is listed | Pilot: B0 881 CPU s on the last tree, B1 126 to 323 CPU s at the last eleven port commits |

**Lines 1 to 3 need Bd at every BMB commit of the subset.** A commit without a Bd row is not read as a cost of zero: the harness prints the lines with Bd only when the Bd replay covers every commit the B1 replay covers, and otherwise says how many it covers. The pilot's figures in the last column are without Bd (the arm did not exist); no figure with Bd has been taken beyond a trial of the arm on the first commits of the range.

**The limit of line 5.** The outside review's point is that the three known unsound reuses of the cache were all on type declarations, and that the generated histories had none. This history has them (section 11, point 1), and line 5 audits every commit that touches one. But the audit compares two verdicts on trees that the project accepted: if every definition of every such tree verifies from nothing, B1 and B0 agree whether or not the cache reused something it should not have, and line 5 passes without having tested the reuse. A reuse is unsound only when the reused verdict is wrong, and showing that needs a tree with a definition that no longer verifies after a type edit. The real history may contain such trees only by accident (a commit that was broken when written). Making them (mutating type declarations and asking whether B1 still rejects what B0 rejects) is constructed material and belongs to a separate, labelled measurement, not to this replay. The report therefore states, next to line 5, how many audited commits had any definition that B0 did not verify; if the number is zero the line is reported as *not exercised*, not as held.

**The two checks do not establish the same thing, and no line above says they do.** BCB showed on its generated trees that the Rust tests kill the mutants that break a contract. Nothing of the kind is shown here: this replay injects no fault, so it measures no detection at all, by either oracle. What each side's gate looks at is different and is reported as such (section 11, point 2): the BMB gate charged here is proof only; the Rust gate is output comparison and assertions only. A result "B1 is cheaper" is a result about the cost of two gates that the same project chose for the two sides, not about equal assurance.

## 7. What is reported whatever the outcome

Every row, including failing gates and failing tests, with their first failing names; the three subsets; the four Rust accounts; B0 at its samples; the cost of B1 on an unchanged tree; the distribution of definitions written per commit and of keys that changed without being written; the machine of every start of the run, its load, and every continuation; every deviation from this text; the pilot's figures beside the registered ones.

## 8. The trunk half (drafted; arms not built)

On the real history the trunk replay would be: commit k, taken as written against the tree W commits of its side earlier, is cherry-picked onto that tree and offered to a trunk that has moved on.

- **Arms** as in `bench/trunk`: F (definition-level merge, whole incremental gate), FQ (the same as a queue), T (by verdict), G (`git merge-file` per file, build and tests), Q (the same as a queue).
- **An integration failure** is a commit that an arm let onto its trunk and whose tree fails the truth check: for BMB the gate from an empty cache (B0) on the merged tree; for Rust `cargo build` and the whole `cargo test` on the merged tree. The truth check is outside every arm and charged to none.
- **Refutation lines** as registered for `bench/trunk` (no integration failure of the BMB arm; the cheapest BMB arm against the cheapest Rust arm with the 0.9 to 1.1 band).
- **Why it is not built yet.** `real.py stale` measures the precondition: how many commits of the real history can be taken as written earlier at all. The figures are in `FEASIBILITY.md`; they decide whether this half has enough rows to be worth registering (decision D).
- What it needs that does not exist: a definition-level merge of two real BMB trees (the trunk harness merges generated plans, not source text), and a Rust truth check that costs one full test run per distinct merged tree.

## 9. The maintainer's decisions (2026-12-04)

The eight questions this draft left open were decided on 2026-12-04, after the pilot's figures were known (section 10 says what that means). What still has to be built before registration is listed after the table.

| | Question | Decision |
| --- | --- | --- |
| A | The range and the primary subset | The range is the whole port: first commit `df5b9abb`. The last commit is **`lang-bmb`'s main at 2026-12-18 00:00 UTC** (the last first-parent commit of main before that time), a commit that does not exist when this is written. The **primary subset is (iii)**, the commits after the port was complete (after `48744ffb`); (i) and (ii) are printed beside it and labelled secondary. Known cost: the commits between this date and the last one are written by people who know they will be measured |
| B | The fixed compiler's commit | The last commit of the range. The change that removed the repeated work of a warm run is therefore in it; the pilot's figures (compiler `b09093b0`) are not compared with the registered ones |
| C | Whether the BMB side is charged for the port's differential tests | Yes, as a second BMB arm: at each port commit, that commit's own Rust compiler (from the Rust arm's target directory) and that commit's cases. The cost is printed apart from the proof's, and lines 1 to 3 are judged with it included |
| D | Whether the trunk half is built | No (`FEASIBILITY.md` section 7) |
| E | A coverage-based Rust arm | Only if the registered result lands between Rbt and R1c; it is then its own registration |
| F | The 5% rule of line 4 and the band 0.9 to 1.1 | As drafted |
| G | A constructed several-crate Rust arm | Not in this replay |
| H | A fault-injection measurement on type declarations | Yes, as a measurement of its own with its own registration, after the arm of decision C exists. Line 5 of this replay stays as drafted, with its limit |

**Before registration.** Done: the arm of decision C in `real.py` (`bd`, tried on the first commits of the range only); the per-definition comparison of line 5 (`reuse_audit`, `--b0-at types:`); sections 3 to 6 rewritten to these decisions. Not done: the `MANIFEST` of the harness (written when the harness stops changing); the history file made from the two hashes once the last commit exists; the constant `LAST` in `real.py`. The maintainer reads the registration before the run.

## 10. Known threats

- **One code base, one project.** The history is the port of one compiler by the project that makes the compiler. Nothing generalises from it without a second history.
- **The compiler under test is the subject.** The proof cache, its keys and their cost were developed with this port as their main workload; the last commits of the range are changes to the proof key made because of this port's proof cost. A fixed compiler from the end of the range replays the early history with machinery that was tuned on it.
- **The shape of the history.** Most BMB commits of the range port existing Rust code in bulk: they add hundreds of definitions that must be proved for the first time, while the Rust side, written earlier, changes little or nothing in the same commit. Such a commit measures "prove new code" against "nothing", not an edit on both sides. Subsets (ii) and (iii) exist for this reason.
- **Unequal programs before the port was complete.** At an early commit the BMB side is a part of the compiler and the Rust side all of it with its whole test suite.
- **A fixed compiler is not what happened.** When these commits were written, a change to the compiler invalidated the port's whole proof cache (the cache key holds a hash of the compiler's sources), so the project re-proved the port from nothing at many of these commits. B1 with a fixed compiler measures the history as a user of a stable compiler would have lived it; B0 is closer to what the project paid. The standard library is the fixed compiler's, not the commit's.
- **Checks of unequal strength** (section 6) and **differential tests not charged** (section 4).
- **Solver time varies.** One run per commit; no repeat. A proof that passes within the resource limit on one run can be slower on another; rows near a limit are not identified.
- **The host.** A cloud container; the pilot's machine is named in its rows. A registered run that is cut and continued on another machine must say so, as the trunk run did.
- **Choices made after seeing pilot figures.** The R1c account (charging Rust only at commits that change the crate, not at commits that change only files its tests read) and line 2 (the floor Rbt in place of a coverage-based arm) were both chosen after the first sizing of the Rust suite. R1c lowers the Rust side's cost and line 2 raises the bar for BMB; neither moves the result toward BMB. The 5% rule was written before any gate outcome was known. Lines 3 and 5, arm B1p and the component table were added after the whole pilot was known, in answer to the outside review; line 3 was written knowing the pilot's proof-only figures. The pilot fails line 2 and the line was kept as written.

## 11. Answers to the outside review of the generated-history results

Four points and one question were passed on while the pilot ran. Each is met, or named as a limit with the reason. The figures are the pilot's (`FEASIBILITY.md`, `results/pilot-1/`).

**1. The history must contain type declarations that are edited.** Met for the history; a limit for what it can show.

- 61 of the 93 port commits add a type declaration (502 declarations), 39 change one (72 declarations), 1 removes one. After the port was complete, 6 of the 11 port commits change a type declaration (16 declarations) and 3 add one (9).
- At those commits the proof keys of definitions the commit did not write change in bulk (after the port was complete: up to 329 at one commit), so the cache's handling of type edits is exercised at most of the commits the claim is about.
- Line 5 audits every such commit against a proof from nothing. The audit is in the harness (`reuse_audit`: every row lists its unverified definitions, and the table compares the kept cache with the empty one at each audited commit); it has not been run over the range. The limit is stated under line 5: on accepted trees the audit can pass without testing the reuse, and the report must then say *not exercised*. Decision H is the measurement that would exercise it.

**2. The same detection oracle on both sides.** A limit, named; the costs are split by oracle.

- This replay measures cost, not detection: no fault is injected, so there is no detection to report by oracle. The only detections it can see are gate failures of real commits (pilot: none on either side).
- By oracle, what is charged: BMB, **proof only** (B1p; B1 adds the product build). Rust, **output and assertions only** (the crate's tests run the compiler and compare what it does with expectations; there is no proof. The test sources were not read one by one for this draft). The BMB side's output oracle exists: the port's differential tests compare the port's output with the Rust compiler's, byte for byte. Under decision C they are charged (arm Bd, section 4), so the BMB side is charged for proof and for output comparison and the table shows the two apart. The two sides are still *not* judged by one oracle: the Rust side has no proof, and the two output comparisons are different suites.
- What would meet the point beyond that: decision H, if detection and not only cost is to be compared. With C alone the report still must not describe the BMB side's check as equivalent to the Rust side's.

**3. A refutation condition that can actually fail.** Met: section 6 gives each line its refuting outcome, and none holds by a gate of the harness. Line 2 is failed by the pilot as it stands.

**4. A Rust arm that is not a single crate, and a cost table by component.** The table is met; the arm is a limit.

- The component table and the ratios without the product build are in the harness (`real.py table`, with a proof-only replay) and in section 5; line 3 judges the ratio without the product builds.
- The several-crate arm is not built, for the reason in section 4: one workspace member at every commit; a split would be constructed. What the pilot says about how much such an arm could matter on this history: the Rust builds are already the small part. Over the three crate commits of the slice the incremental `cargo build` cost 57 CPU s in all and the test build 73 CPU s, against 6,473 CPU s of test run. A split into crates can lower the two builds (toward zero) and the test run (toward the tests of the crates downstream of the change). Against the builds BMB already loses on the pilot (line 2), so a split cannot move that reading toward BMB. Against the test run it could move line 1 toward Rust by at most the share of the test run that belongs to crates not downstream of a change, which this draft has no measurement of. So line 1, if it holds, holds against *this crate layout*, and the report must say so.

**Does the history contain real semantic merge conflicts?** No real merge at all, so none in the strict sense: the range has no merge commit; every commit was written on top of the one before. What the history does contain, from `real.py stale`: taken one commit back, 8 port commits apply cleanly as text, write no definition that the skipped commit wrote, and are rejected by `bmb check` on the resulting tree (4 at two commits back, 3 at four, 3 at eight). These are conflicts that a write-overlap test does not see, which the generated trunk histories did not have. But they are a commit using what its predecessor added, not two people's concurrent work colliding; whether they count as semantic conflicts for a trunk measurement is part of decision D. No proof was run on these trees, and the Rust side was only tried as text.
