# Trunk replay: concurrent work on one trunk (H-TRUNK, ADR-0145; the third measurement of ADR-0154)

**Status: frozen on 2026-12-02, before the first registered row.** `MANIFEST` records the pair set and the harness files. The verdict lines were revised once after an unregistered pilot and before the freeze (line 3, below); the pilot's figures and the reason are kept here.

ADR-0154 asks: several agents commit to one trunk; integration failures and total tokens are compared with Rust using branches and merges. This directory is the deterministic layer of that measurement: no model runs. It measures what the trunk does with commits that were written against a stale head: how many it lets in, how many it sends back, how many it lets in wrongly, and the CPU its checks take. The model layer (total tokens) is opened only if this layer shows that the arms treat some commit differently (verdict line 5).

A commit history of BCB (`bench/bcb`) is replayed as a trunk. Commit k is taken as written against the trunk as it was W commits earlier (the staleness, `--window`). Nothing is made up: the edits are the history's, and what is measured is how the trunk receives each of them at staleness W.

| File | Contents |
| --- | --- |
| `trunk.py` | the replay (`run`), the pair set as two-commit trunks (`pairs`), the tables and verdict lines (`table`), `manifest` |
| `judge.py` | the commutation verdict of ADR-0065 from three versions (base, the trunk's changes, the commit) with `bmb reads` and `bmb weaken --readers`, and its finish on the merge: only the overlapping readers are proved again (`bmb verify --def`, ADR-0065 decision 4). Variants `world` (the registered one) and `none` |
| `semantic.py` | generator of the semantic-conflict pair set (12 families, 16 pairs each, 192 pairs). `semantic.py check` regenerates the set and compares it with `MANIFEST` |
| `test_trunk.py` | gate tests. The default group starts no process; `TRUNK_SLOW=1` adds the group that runs every arm on a 20-commit history at N=100 |
| `MANIFEST` | SHA-256 of the pair set; of the harness files once frozen |

```
python3 bench/trunk/trunk.py run H.jsonl --work W --out R.jsonl --window 4      # arms t,f,fq,g,q; the same command continues a stopped run
python3 bench/trunk/trunk.py pairs --work W --out P.jsonl                       # the pair set, arms T and G
python3 bench/trunk/trunk.py table R1.jsonl R2.jsonl .. P.jsonl                 # counts, cumulative CPU, the verdict lines
python3 bench/trunk/trunk.py manifest                                           # check MANIFEST
python3 bench/trunk/test_trunk.py                                               # gate (no process started)
TRUNK_SLOW=1 python3 bench/trunk/test_trunk.py                                  # gate with bmb, cargo, git
```

`H.jsonl` is a BCB history (`python3 bench/bcb/bcb.py manifest --histories DIR` makes the frozen ones and checks their hashes). The compiler is `$BMB` or `target/release/bmb`; the first run copies it to `W/bin/bmb` and every run uses that copy.

## Staleness and dependence

- **Base.** Commit k is written against the head after commit k-1-W. With W commits between a commit's base and its entry, W is its staleness.
- **Dependence.** The histories are sequential, so a commit can depend on the commits just before it. The base is walked forward, one commit at a time, until the commit applied alone to it (a) applies, (b) changes it with every one of its edits, and (c) checks and proves (BMB). The commits passed that way count as already there when the commit was written. A row has `base` and `stale` (the staleness left, W').
- **What a commit wrote.** A history edit records resulting values. On a base other than the one it was drawn on, an edit can set a field to the value it already holds. A commit's edits are therefore reduced to what they change on its base (`effective`), and that is what is merged. An edit that changes nothing at all on a base is (b) above: for example a commit that takes a postcondition out again depends on the commit that put it in.
- **Each arm has its own trunk.** A commit that is sent back is not on that arm's trunk afterwards; nobody repairs and resubmits it. The base of a later commit is that arm's own trunk at the base commit. When the commit alone no longer applies there, changes nothing with some edit, or no longer proves, the row is `orphaned` (with the reason) and the commit is skipped: it was written on a commit this trunk does not have.

## Arms

| Arm | How the trunk takes a commit | What it runs (the cost) |
| --- | --- | --- |
| **T** (BMB, by verdict) | The changes between the base and the head are one edit, the commit the other. `judge.py` gives the verdict (`world`). `independent`: it enters as it is. Conflict with disjoint write sets: the conflict readers are proved again on the definition-level merge through the arm's kept cache; when they prove it enters (`reproved`), otherwise it is sent back (`reproof-failed`). Overlapping write sets: sent back (`write-overlap`) | `bmb reads` of the three versions, `bmb weaken --readers`, `bmb verify --def` (or `bmb check` when no reader is left); for an accepted commit, the proof of the commit alone on its base into the same cache (`seed`) and the B1 command of BCB on the new head through it (`build`) |
| **F** (BMB, the whole gate at every merge) | The definition-level merge is built and proved whole through the kept incremental cache. No merge exists when both sides wrote one definition (`write-overlap`). Sent back with `gate-failed` or `tests-failed` | the B1 command of BCB: `bmb build --cache C --stats S src tests driver -o exe`, then the remaining tests the R2 rule selects |
| **G** (Rust, branch and merge) | `git merge-file` per unit file of the twin. A conflict sends the commit back (`text-conflict`). A clean merge is built and tested; sent back with `build-failed` or `tests-failed` | `git merge-file`, `cargo build`, `cargo test --no-run`, the tests the R2 rule of BCB selects |
| **Q** (Rust, merge queue) | As G, but W commits are merged one after another and tested as one batch. A failing batch is split in halves and each half is settled in turn. A candidate that already failed in the batch is not built again (after the first half has entered whole, the second half on top of it is the candidate that failed) | per tested candidate, the same commands as G |
| **FQ** (BMB, merge queue; added after a pilot, before the freeze) | The BMB counterpart of Q. W commits are merged at definition level onto the trunk one after another; a commit whose merge onto the batch so far does not exist is sent back (`write-overlap`, as by F). The batch is gated once with F's gate; a failing batch is bisected exactly as by Q (same batching rule, a failed candidate not built again, the batch's cost on its last row). Truth, orphans and send-backs are counted as for F. At W = 1 it makes F's decisions (a test) | per gated candidate, F's command (B1 through the arm's kept cache, then the remaining tests the R2 rule selects against the trunk's head) |

- F is the baseline that the refutation condition of H-TRUNK names; G and Q are the baselines ADR-0154 names. Q is there for fairness: a merge queue is how a Rust team puts many commits on one trunk.
- FQ is there for the same fairness on the BMB side: the registered design gave only Rust a merge queue. A pilot (body-heavy-1k, W = 4, 40 commits, compiler lang-bmb `deec6f77`, not registered) gave cumulative CPU T 64.2 s (45.5 s without the builds), F 20.0 s, G 50.2 s, Q 15.2 s, with no send-back and no integration failure in any arm: T's verdict commands each recompute every key, and only Rust had a merge queue, so the comparison of the best arm of each language was missing. FQ is one of the default arms since the freeze.
- A trunk has an executable of every head, whichever arm took it. T is therefore charged an incremental build of each commit it accepts: the B1 command (`bmb build --cache C --stats S src tests driver -o exe`, the driver of the tests the R2 rule selects, as F) through the arm's kept cache. The tests are not run: T's decision is the verdict. Before the build, the commit alone on its base is proved into the same cache (`bmb verify --cache` of the commit with its tests, cost kind `seed`), so the build's proofs hit the cache (`proof_misses` 0 in every accepted row of the slow test). Both are charged: F is charged for proving what a commit wrote in its gate and G and Q for running its tests, so T is charged for proving it too; the `seed` field repeats that cost so its share can be read. A definition can still be encoded again (`encoded`): the cache keeps one entry per definition, and the seed proof of an older neighbour can replace the head's; its obligations then hit the obligation cache. `proof_cpu` is the row's CPU without the build (the verdict, the re-proofs and the seed proof).
- Commit 0 is the warm-up (`"status": "initial"`): T and F prove and build the initial tree, G and Q build it and run every test. The warm-up is in the rows and is not part of the cumulative CPU.
- A batch of Q closes early when the next commit's base is a commit still in the queue. A batch's rows are written together when it is settled; its cost is on its last row (`batch` is the first and last commit of the batch).
- The R2 selection of G and Q is taken against the trunk's head (the last tree that passed), not against the last candidate tested.

## Rows

One header line per run (machine, toolchain, this repository's commit, the BCB manifest, the compiler's path and hash, the product's commit when `$LANG_BMB` is set, the history's hash, the state of this harness against `MANIFEST`), then one line per commit and arm.

| Field | Meaning |
| --- | --- |
| `arm`, `k`, `window` | the arm (`T`, `F`, `FQ`, `G`, `Q`), the commit, W |
| `base`, `stale`, `behind` | the base commit after the dependence walk, the staleness left (k-1-base), the commits that entered this arm's trunk after the base |
| `status` | `accepted`, `sent-back`, `orphaned`, `skipped`, `initial` |
| `how` | for `accepted`: `independent`, `reproved` (T), `gate` (F), `tests` (G), `batch` (Q); `text-merge` (G in `pairs`) |
| `reason` | for `sent-back`: `write-overlap`, `reproof-failed`, `no-merge` (T); `write-overlap`, `gate-failed`, `tests-failed` (F); `text-conflict`, `build-failed`, `tests-failed` (G, Q). For `orphaned`: `does-not-apply`, `no-effect`, `does-not-prove`. For `skipped`: `merge-not-a-plan` |
| `cost`, `cpu`, `wall` | per kind of command `[calls, CPU seconds, wall seconds]`, and their sums. CPU is user + sys of the command and everything it waited for (`wait4`), as in BCB |
| `reproved`, `obligations`, `conflicts`, `queries`, `write_overlap` | T: definitions proved again and their obligations, conflicting read rows, reader rows asked of `bmb weaken`, definitions both sides wrote (the compiler's write sets) |
| `proof_cpu` | T: the CPU of the row without the build (the verdict, the re-proofs and the seed proof) |
| `built`, `encoded`, `proof_misses`, `tests`, `tests_of`, `seed` | T, accepted: whether the build passed, definitions it encoded again, obligations it asked the solver (cache misses), the tests its driver calls and of how many, and the cost of proving the commit alone into the cache (`[calls, CPU, wall]`; also in `cost` as kind `seed` and in `cpu`) |
| `encoded`, `tests`, `tests_of` | F: definitions the gate proved again, remaining tests selected, of how many |
| `encoded`, `tests`, `gates`, `batch` | FQ (on the batch's last row): definitions its gates proved again, remaining tests selected, candidates gated; the batch |
| `tests`, `gates`, `text_conflicts`, `batch` | G, Q: tests run and candidates tested (on the batch's last row), unit files in conflict, the batch |
| `merge` | whether the definition-level merge exists: the commit's edits apply to the head and no definition was written by both (write sets by the BMB text of the definitions) |
| `truth` | the truth check on the tree the commit makes on this trunk (the head with the commit's edits): BMB arms, the whole proof; Rust arms, the oracle. `null` when the edits do not apply to the head |
| `truth_merge` | `truth` when `merge`, else `null` |
| `truth_bmb` | Rust arms: the whole BMB proof of the same tree (a cross-check of the oracle; not part of a verdict line) |

## Metrics

| Metric | Definition |
| --- | --- |
| Integration failure | a commit that entered (`accepted`) and whose tree fails the truth check (`truth` is not `true`) |
| Sent back | a commit the trunk did not take. A **false send-back** is one whose definition-level merge passes the truth check (`truth_merge` is `true`) |
| Integration CPU | the sum of `cpu` over the rows of an arm (warm-up excluded); for T it includes the build of each accepted commit |
| Proof-only CPU | T: the sum of `proof_cpu` (reported beside the integration CPU; not a verdict) |
| Accepted by verdict alone | arm T: the share of offered commits that entered as `independent`, without any proof |

The truth check is outside every arm and charged to none. For BMB it is the whole proof of the tree (`--truth cache`: through a cache no arm uses; `--truth cold`: without caches). For Rust it is the oracle of BCB: an `s_NAME` test with the large input set (`rtests.strong_cases`) for every executable definition that reaches, through calls and contract checks, a definition that differs from the last tree that passed; a tree that does not build fails. Verdicts are kept by tree digest in `W/memo.jsonl`, so arms and windows that reach the same tree share them. `W` belongs to one compiler.

## Histories

| History | Arms | Use |
| --- | --- | --- |
| BCB `body-heavy-1k`, `contract-heavy-1k` (frozen by `bench/bcb/MANIFEST`), W = 1, 2, 4, 8, 16 | T, F, FQ, G, Q | the comparison the verdict lines are about |
| The semantic-conflict pair set (192 pairs, frozen by `MANIFEST` here) | T, G | detection power: each pair is a two-commit trunk with W = 1. Not read as a rate |

The pair set is generated, with families built to contain semantic conflicts, so the share of pairs that conflict says nothing about how often such conflicts happen. It shows whether an arm stops them. It has no Rust twin and no tests: in `pairs`, arm G is the text merge of the BMB files alone (a clean merge enters) and the truth check of both arms is the BMB proof. The row is that of the second commit (B, written against the base, meeting a head one commit ahead); the first (A) enters a trunk that has not moved. Pairs whose base, A or B does not prove are `skipped` (`invalid-pair`).

## Limits

- **Generated histories without structs.** The BCB histories edit bodies, contracts, predicates, and add and remove leaf functions. They have no type declarations. The edits that real work was found to make most often on types (adding members) are not in this measurement.
- **Staleness is imposed, not observed.** The histories are sequential. A commit is replayed as if written W commits earlier; no two authors worked at the same time. The histories' own rate of semantic conflict between neighbouring commits is low by construction (every commit was drawn on the tree before it), which is why detection power is shown on the pair set.
- **The port history is not covered yet.** The history of real edits (the compiler's port) has no Rust twin commit by commit; it can only compare T with F. This harness reads BCB histories only.
- **Nothing is resubmitted.** A sent-back commit is gone, and what was written on it is orphaned. The arms' trunks drift apart after the first send-back, so later rows of two arms are not rows about the same tree. The cumulative CPU of an arm is over the commits that arm was offered.
- **What each arm's cost holds.** T: queries, re-proofs, and for each accepted commit the proof of the commit alone into its cache and the build (B1 without running the tests). F: the build and the remaining tests (B1). G and Q: build and tests. T's proof-only cost is a separate column. `--f-gate verify` makes F the proof alone (`bmb verify --cache --stats`), to see how much of C_F is the build; the registered comparison is with `build`, and T's charged cost.
- **The commit's own proof is charged.** T's build finds the commit's proofs in its cache because the commit alone is proved there first, and that proof is in T's `cpu` (`seed` shows it apart). The integration cost is what the trunk does: F re-proves what a commit wrote and G and Q re-run its tests, and are charged for it.
- **Dependence and orphaning are decided by the BMB proof for every arm**, the Rust arms included (the twin is the same plan rendered).
- **A clean text merge that is not the text of a plan.** The trunk of G and Q is kept as a plan (the history's edits apply to plans). When `git merge-file` merges cleanly but the result is not what the plan with the commit's edits renders to, the merged text is built and tested alone: a failure sends the commit back as usual; one that passes cannot be followed and is `skipped` (`merge-not-a-plan`; it does not enter). `table` counts these. A scan of small histories without git (units only one side changed) found none.
- **The Rust oracle is weaker than the proof.** It runs a few hundred inputs per definition. `truth_bmb` shows where the two disagree. The oracle assumes the initial tree passes it (it is proved, and the twin's assertions are the contracts).
- **A continued run.** The first commit after a continuation can find partial work of the interrupted moment in the caches (as in BCB). A run that was stopped by `--upto` and then continued further closes Q's last batch early at the stop; registered runs do not use `--upto`.
- **Q with W = 1 is G.** It is run all the same; the two rows of a commit then differ only by host variation.

## Verdict lines (registered before the first registered row)

**Revised once, on 2026-12-02, after the pilot above and before any registered row** (approved by the maintainer). Line 3 as first written compared T alone with the cheaper Rust arm; T is not the cheapest sound way to run a BMB trunk, and only Rust had a merge queue. Line 3 now compares the cheapest arm of each side. The change was made knowing the pilot's figures (one cell, 40 commits), in which the first wording put BMB at about 4 times the cheaper Rust arm and the new one at about 1.3 times; both are printed by `table` (the first wording as line `3a`, not a verdict). Lines 1, 2, 4 and 5 are as first written; line 2 is expected to be refuted and is reported as it comes out.

1. **First clause of H-TRUNK (no integration failure).** One integration failure of T refutes it. On the pair set, T letting in one of the pairs whose merge fails the truth check (58 expected) refutes it.
2. **Second clause of H-TRUNK (cost).** For the two BCB histories and each W, the cell is refuted when C_T >= C_F. The clause is refuted when a majority of the cells is. C_T is T's charged cost: with the seed proof and the build of each accepted commit. The proof-only cost is printed beside it and judges nothing.
3. **The comparison of ADR-0154.** In each cell the BMB side is the cheapest of T, F and FQ and the Rust side the cheaper of G and Q, each by cumulative CPU (T's cost is its charged cost, with the seed proofs and the builds). When C_BMB / C_Rust is between 0.9 and 1.1 the cell **cannot be judged (host variation)**; the band is that of BCB (`bench/bcb/results/inf19/`) and applies to both sides alike. Integration failures of the chosen BMB arm must be <= those of the chosen Rust arm.
4. **Send-backs.** When the share of false send-backs of T is higher than the share of false conflicts among the text conflicts of G, it is written down that T is at a disadvantage in the model layer (the model layer judges it).
5. **Opening the model layer.** When the number of send-backs and the number of integration failures of the two arms are equal in every cell, the model layer is not opened and the token clause of the third measurement is reported as "no event separated the two arms". Otherwise the model layer is put up for approval.

How `table` evaluates them (fixed here, where the lines leave a choice):

- The cells of lines 2 to 5 are the runs of `body-heavy-1k.jsonl` and `contract-heavy-1k.jsonl` with W in {1, 2, 4, 8, 16}, the whole history, `--variant world`, `--f-gate build`. Given other runs only, `table` prints the same lines and says that they are not a verdict. A header that does not say `harness: frozen`, or says the repository had uncommitted changes, is listed as not a registered run.
- Line 2: a majority is more than half of the cells that have both T and F.
- Line 3: the cheapest arm of each side is chosen per cell by cumulative CPU, and those arms' integration failures are the ones compared.
- Line 4: over all cells that have T and G, (false send-backs of T) / (send-backs of T) against (false text conflicts of G) / (text conflicts of G); a share with nothing below the line is 0.
- Line 5: "the two arms" are T and the Rust arm of line 3.

## To check at the first run

What the first run of the slow tests showed (20-commit `contract-heavy` history at N=100, W=2, and the first 8 pairs; small, not a measurement):

- The tests passed without a change to the commands: the rows of `bmb reads`, `bmb weaken --readers` and `bmb verify --def` are read as below.
- T: 19 accepted (18 `independent`, 1 `reproved`), 1 sent back (`write-overlap`). F: 19 accepted, 1 sent back (`write-overlap`). G and Q: 16 accepted, 3 sent back (`text-conflict`), 1 orphaned (`does-not-prove`). No integration failure in any arm.
- `skipped` (`merge-not-a-plan`): 0 rows. Rows where `truth` and `truth_bmb` differ: 0.
- T's builds: every one passed with 0 proof cache misses; 38 definitions were encoded again over the 19 builds (the one-entry-per-definition replacement above).
- Pairs: 8 of 8 accepted by both T (`independent`) and G (`text-merge`), every one with `truth` true.

The points, as written before that run:

- `TRUNK_SLOW=1 python3 bench/trunk/test_trunk.py` passes (it is the first time the arms' commands run).
- `judge.py` reads the compiler's rows as the earlier harness did: `bmb reads` (`def`, `uses`, `contract`, `decl`, `reads[kind, path, digest]`, `type` rows), `bmb weaken --readers` (one `verdict` row with `revealed` per reader, in the order asked; a `summary` row with `queries`), `bmb verify --def` (exit code 2 for an unknown name; `status` rows with `obligations`).
- A failing proof makes `bmb build` and `bmb verify` exit with a code other than 0 and still write `--stats`.
- The count of `skipped` rows (`merge-not-a-plan`) and of rows where `truth` and `truth_bmb` differ; both are expected to be near 0.
- The cost of the truth check and of the dependence probes, which is outside the arms and not in any row: one whole proof through the ground cache per distinct tree, and for the Rust arms one `cargo test --no-run` with oracle tests per distinct tree.

## Results and later checks

Added after the freeze; nothing above is changed by it.

| Directory or file | Contents |
| --- | --- |
| `results/registered-1/` | the registered run (ten cells and the pair set) and its verdict lines |
| `results/supplementary-1/` | four cells repeated with the fixed compiler (arms F, FQ, G, Q); not a registered verdict |
| `results/supplementary-2/` | the pair set with the fixed compiler, a truth check without caches and arm F, and the cold proofs with five compilers that show why the pair set has 46 failing merges where the earlier replay had 58 (the "58 expected" of verdict line 1 was written from that replay); not a registered verdict |
| `pairs_supp.py`, `test_pairs_supp.py` | the driver of `results/supplementary-2/` and its tests. It imports `trunk.py` and is not one of the frozen files |
| `../recheck-2026-12/` | the cost of every arm by component (product build, test build, test run, proof), the ratios with and without Rust's product build, and how T and F decided the ten cells, recomputed from the rows |
