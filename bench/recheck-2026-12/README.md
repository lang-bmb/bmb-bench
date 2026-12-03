# A recheck of the published rows of BCB and of the trunk replay (2026-12-03)

Seven statements about the rows of `bench/bcb/results/2a14e/` and `bench/trunk/results/registered-1/` were checked against the committed rows and the harness code. This directory holds the result, the script that recomputes every figure from the rows (`recheck.py`, standard library Python, no toolchain needed) and its output (`tables.md`). One statement (S6) needed new runs; their rows are in `bench/trunk/results/supplementary-2/`.

Nothing here is a registered verdict, and no registered file or verdict line is changed. The registered conditions were read as registered; this file says what the same rows also show.

```
python3 bench/recheck-2026-12/recheck.py            # every table of tables.md, from the rows
python3 bench/recheck-2026-12/recheck.py --check    # the same, compared with tables.md
```

| File | Contents |
| --- | --- |
| `recheck.py` | reads `bench/bcb/results/2a14e/rows/`, `bench/trunk/results/registered-1/`, `supplementary-1/`, `supplementary-2/` and `earlier-pairs.json`; writes Markdown |
| `tables.md` | its output, unedited |
| `earlier-pairs.json` | the pair-by-pair table of the earlier replay of the pair set (columns k, family, parameters, "merge proves"), copied from lang-bmb's history at `faab1b8e`, `dev-docs/experiments/commute/results.md`. `recheck.py --extract` writes it from a lang-bmb checkout named by `$LANG_BMB`; with `$LANG_BMB` set every run compares the copy with that source |

## The statements

| | Statement | Result | Figures computed from the rows |
| --- | --- | --- | --- |
| S1 | The planted-defect counts B1 1,075 against Rust 693 (N = 1,000) do not compare like with like: the Rust tests see only the contract assertions and panics, B1's remaining tests also compare output with expected values | **Holds** | 2,392 planted. B1 1,075 = 795 by a failed proof + 280 by output comparison alone. R0 700, R1 700, R2 693. B1 catches and R0 (every Rust test) misses: 375 = 280 output only + 95 proof only |
| S2 | The registered refutation condition "B1 < R2" cannot be met while the equivalence property the gate tests holds | **Holds** | Row by row R2 ⊆ R1 ⊆ R0 ⊆ `proof` ⊆ B1 in all 2,392 rows: caught by R2 and not by B1: 0; caught by R0 and not by the proof: 0 |
| S3 | A range of the cumulative ratio at N = 10,000 has to include `body-only` | **Holds** | C_B1/C_R1: `contract-heavy` 0.486, `body-heavy` 0.562, `body-only` 0.677: 0.49 to 0.68. With four events 0.508, 0.586, 0.707 |
| S4 | The cumulative ratio compares compile paths more than test selections | **Holds** | Running the tests is 1.92% to 2.95% of C_R1 and at most 4.88% of C_R0; the two cargo builds are the rest. Without Rust's product build, C_B1/C_R1 is 0.459 to 0.547 at N = 1,000, and 0.919 (`body-only`), 0.768 (`body-heavy`), 0.668 (`contract-heavy`) at N = 10,000; over the ten trunk cells 0.461 to 0.517 |
| S5 | With cost measured under R2 as well (the selection the defect condition uses) the ratio is 0.35 to 0.40 at N = 1,000 and 0.50 to 0.69 at N = 10,000 | **Holds** | C_B1/C_R2: 0.346, 0.384, 0.404 at N = 1,000 (depth 2 and 6: 0.370, 0.385); 0.496, 0.574, 0.694 at N = 10,000 |
| S6 | The pair set had 58 merges that fail (a text merge lets 57 in) in an earlier replay and has 46 (45) in the registered run, under the same pair-set SHA-256; by family `opaque_rewrite` 10 → 0, `post_weaken` 6 → 4 | **Holds; the cause is a change of the language's proof rule, not the cache and not the harness** | Counts confirmed on both sides. A cold proof with the compiler before and after lang-bmb `1aa7a52f` (the default proof context, 2026-11-08) gives 58 and 46; the registered compiler's cold proof and the fixed compiler's give 46, the same 46 pairs. See "The pair set" below |
| S7 | In the ten trunk cells T and F decide every commit alike, every send-back is `write-overlap`, and no semantic conflict reached a trunk; detection of semantic conflicts rests on the pair set, where F was not run | **Holds** | 10,000 commit rows per arm: T and F differ on 0. T: 9,610 `independent` + 173 `reproved` accepted, 127 sent back, all `write-overlap`, `reproof-failed` 0. F: `gate-failed` 0, `tests-failed` 0. Offered commits whose definition-level merge fails the truth check: 0 in any of the five arms. F is now run on the pair set (`supplementary-2`): it sends back the same 46 as T |

## Cost by component

All figures are sums of the `cpu` fields of the committed rows (user + sys seconds); `tables.md` has every history and cell, the four-event variant and the supplementary cells.

BCB, warm rows (0 events). Rust runs two compile commands per commit, `cargo build` (the product) and `cargo test --no-run` (the test build), then the test executable under each selection. B1 runs one, `bmb build --cache` (the proof gate and the executable of the remaining tests; the rows do not hold the two apart), then that executable.

| History | Rust product build | Rust test build | Rust test run R0 / R1 / R2 | C_R1 | B1 proof + build | B1 test run | C_B1 | C_B1/C_R1 | without the product build | C_B1/C_R2 | without the product build |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-only-1k` | 348.6 | 855.8 | 61.8 / 36.6 / 3.2 | 1,240.9 | 487.2 | 1.2 | 488.4 | 0.394 | 0.547 | 0.404 | 0.569 |
| `body-heavy-1k` | 370.7 | 971.2 | 66.4 / 39.4 / 3.1 | 1,381.2 | 515.0 | 1.2 | 516.1 | 0.374 | 0.511 | 0.384 | 0.530 |
| `contract-heavy-1k` | 380.4 | 1,011.8 | 68.8 / 40.5 / 3.3 | 1,432.7 | 482.2 | 1.1 | 483.3 | 0.337 | 0.459 | 0.346 | 0.476 |
| `body-only-10k` | 2,930.2 | 7,899.4 | 481.3 / 288.0 / 6.1 | 11,117.6 | 7,523.0 | 1.2 | 7,524.2 | 0.677 | 0.919 | 0.694 | 0.952 |
| `body-heavy-10k` | 3,644.3 | 9,656.5 | 491.1 / 295.3 / 6.0 | 13,596.1 | 7,641.1 | 1.2 | 7,642.2 | 0.562 | 0.768 | 0.574 | 0.791 |
| `contract-heavy-10k` | 4,441.4 | 11,584.7 | 535.7 / 314.2 / 6.6 | 16,340.3 | 7,946.0 | 1.2 | 7,947.2 | 0.486 | 0.668 | 0.496 | 0.686 |

- Of C_R1 the product build is 26.4% to 28.1%, the test build 69.0% to 71.1% and the test run 1.9% to 3.0%. C_R0, C_R1 and C_R2 of one history differ by at most 4.7%.
- "Without the product build" takes `cargo build` out of the Rust sum and leaves `cargo test --no-run` as measured. B1 has no second build to take out: its one executable holds the program and the remaining tests.
- `body-only-10k` without the product build is 0.919 (0.959 with four events), inside the band of host variation (0.9 to 1.1) that the registered verdict applies to its own ratios. The other histories stay below 0.9.

Trunk replay, the ten registered cells (N = 1,000). F and FQ run the B1 command and the remaining tests; G and Q run `git merge-file`, `cargo build`, `cargo test --no-run` and the selected tests; T runs the verdict commands, the commit's own proof and the B1 command.

| Cell | T: verdict / seed proof / build | F: proof + build / test run | FQ: total | G: product build / test build / test run | Q: product build / test build / test run | Cheapest arms | C_BMB/C_Rust | without the product build |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| `body-heavy` W = 1 | 777.0 / 339.2 / 480.2 | 506.0 / 1.2 | 506.0 | 374.9 / 975.8 / 3.1 | 376.8 / 984.0 / 3.2 | FQ, G | 0.374 | 0.517 |
| `body-heavy` W = 2 | 776.0 / 340.2 / 482.3 | 504.0 / 1.2 | 270.6 | 374.5 / 984.4 / 3.2 | 200.0 / 541.7 / 2.0 | FQ, Q | 0.364 | 0.498 |
| `body-heavy` W = 4 | 763.5 / 337.4 / 478.2 | 495.1 / 1.2 | 144.1 | 365.3 / 975.1 / 3.2 | 106.9 / 301.2 / 1.3 | FQ, Q | 0.352 | 0.476 |
| `body-heavy` W = 8 | 801.5 / 362.3 / 511.3 | 520.0 / 1.3 | 88.4 | 381.9 / 1,022.1 / 3.4 | 64.9 / 180.9 / 0.9 | FQ, Q | 0.357 | 0.484 |
| `body-heavy` W = 16 | 787.9 / 365.2 / 513.9 | 502.5 / 1.3 | 54.8 | 364.1 / 979.5 / 3.3 | 39.8 / 105.6 / 0.7 | FQ, Q | 0.371 | 0.507 |
| `contract-heavy` W = 1 | 828.5 / 366.7 / 517.4 | 541.8 / 1.4 | 545.5 | 404.3 / 1,112.9 / 3.9 | 406.3 / 1,114.1 / 3.8 | F, G | 0.357 | 0.486 |
| `contract-heavy` W = 2 | 770.9 / 337.0 / 474.9 | 496.8 / 1.3 | 266.8 | 368.5 / 1,025.9 / 3.5 | 197.2 / 559.1 / 2.2 | FQ, Q | 0.352 | 0.475 |
| `contract-heavy` W = 4 | 748.2 / 329.8 / 462.4 | 475.1 / 1.3 | 140.8 | 352.8 / 987.9 / 3.4 | 104.9 / 303.3 / 1.4 | FQ, Q | 0.343 | 0.461 |
| `contract-heavy` W = 8 | 603.3 / 271.9 / 377.3 | 372.8 / 1.0 | 63.7 | 276.9 / 751.7 / 2.5 | 48.8 / 136.7 / 0.8 | FQ, Q | 0.341 | 0.461 |
| `contract-heavy` W = 16 | 548.7 / 253.3 / 346.0 | 321.3 / 0.8 | 35.1 | 233.0 / 621.5 / 2.0 | 26.9 / 72.3 / 0.5 | FQ, Q | 0.349 | 0.477 |

- The Rust arms' test run is 0.23% to 0.25% of G's cost; the product build is 26% to 28% and the test build 72% to 74%.
- The four cells repeated with the fixed compiler (`supplementary-1`): 0.370, 0.357, 0.367, 0.356 with the product build and 0.509, 0.486, 0.503, 0.483 without.

## Notes on each statement

**S1.** `rtests.test_fn` writes each Rust test as a loop that calls the definition on fixed inputs and drops the result; what can fail is a `debug_assert!` of the twin's contract or a panic. That holds for the `show` (io) definitions too: their Rust tests call them and compare nothing. On the BMB side `bcb.py defects` counts a defect for B1 when the proof gate fails (`proof`) or when the output of a selected remaining test that reaches the planted definition differs from `expected_output`, which `evaluate` computes from the plan (`B1_tests`). A value that is wrong and still within the contract is therefore visible to B1 and to no Rust arm. On the contract alone the counts are 795 (proof) against 700 (R0) and 693 (R2): 33.2% against 29.3% and 29.0%. The 95 defects the proof catches and no Rust test does are not classified by the rows (a mutant that breaks an annotation and not the contract, `annotation_only` of `kills.py`, or a contract violation the fixed inputs miss): no oracle ran on the planted defects.

**S2.** `test_bcb.py` (`check_harness`) asserts on its own small defect run that a defect a Rust test catches also fails the proof (`not r["R0"] or r["proof"]`), that the selections nest and that `B1 == proof or B1_tests`. Those assertions are the design: the Rust tests look only at the contract, and `kills.py` requires `extra` = 0 (a mutant Rust kills and BMB proves). The measurement rows satisfy the same implications in all 2,392 rows, so B1's count is at least R2's for any set of defects. Condition 4 can be met only by a row the gate treats as a defect of the harness or of the proof (a Rust test failing on a mutant that BMB proves). It is a consistency check, and "not refuted" does not come from a comparison that could have gone either way. `kills.py` on the equal-kills set and the defect rows on the proof alone (S1) are the like-for-like figures.

**S3.** The registered condition 1 names `body-heavy` and `contract-heavy`, and `results/2a14e/README.md` reports those two under condition 1 (0.562, 0.486) and `body-only` (0.677; 0.707 with four events) in the note on growth and under condition 3. Any range quoted for N = 10,000 is 0.49 to 0.68.

**S4.** See the tables. The shares say where the ratio comes from: on the Rust side 95% or more of the cumulative cost is two compile commands whatever the selection (97% or more under R1); on the BMB side 99.7% or more is one. The subtraction is arithmetic on the rows: it assumes `cargo test --no-run` would cost the same without a preceding `cargo build` (one crate without dependencies, compiled a second time under `cfg(test)`); no run without the product build was made.

**S5.** The registered cost conditions name R1 and the defect condition names R2. Under R2 the ratio rises by 0.009 to 0.017, because R2's test run is 0.04% to 0.26% of the Rust cost against R1's 1.9% to 3.0%.

**S7.** `tables.md` has the counts per cell. The three commits G and Q sent back for another reason than a text conflict (`build-failed`, commit 345 of `body-heavy` at W = 8 and 16, commit 312 of `contract-heavy` at W = 8) are clean text merges that do not compile; their definition-level merge proves, so they are false send-backs of the text merge, not semantic conflicts. No Rust test failed on a merged tree (`tests-failed` 0).

## The pair set (S6)

The frozen pair set (192 pairs, SHA-256 `46068666…`, the same hash in the earlier harness's `MANIFEST`; family and drawn parameters equal on all 192 pairs) was replayed twice with different counts:

| Replay | Compiler | Merges that fail the proof | Let in by a text merge | `opaque_rewrite` | `post_weaken` |
| --- | --- | ---: | ---: | ---: | ---: |
| Earlier (2026-10-29/30; a table of the 192 pairs in lang-bmb's history, copied to `earlier-pairs.json`) | of that date | 58 | 57 | 10 | 6 |
| Registered (2026-12-02, `registered-1/pairs.jsonl`, truth through one kept cache) | lang-bmb `ce53503b` | 46 | 45 | 0 | 4 |

The twelve pairs that failed then and prove now are pairs 32, 33, 35, 36, 39, 40, 41, 43, 44, 46 (`opaque_rewrite`, B's caller reveals `none` or `pos` only) and 65, 66 (`post_weaken`, B's caller does not reveal the weaker predicate). No pair went the other way. The other ten families are unchanged.

New runs (`bench/trunk/results/supplementary-2/`, one run each) prove each pair's base, A, B and merge without any cache:

| Compiler (lang-bmb) | Truth | Failing merges | `opaque_rewrite` | `post_weaken` |
| --- | --- | ---: | ---: | ---: |
| `faab1b8e` (2026-10-30, the earlier replay's) | cold | 58 | 10 | 6 |
| `2c2ac291` (2026-11-08, the parent of `1aa7a52f`) | cold | 58 | 10 | 6 |
| `1aa7a52f` (2026-11-08, "ADR-0095 implemented: … default proof context") | cold | 46 | 0 | 4 |
| `ce53503b` (the registered run's source commit) | cold | 46 | 0 | 4 |
| `0cc69013` (the fixed keys) | cold | 46 | 0 | 4 |

- **The cause is the language's proof rule.** Since `1aa7a52f` (ADR-0095 decision 1, in the form of ADR-0096) a definition's proof sees, without `#[uses]`, the bodies of the `spec fn`s named in its own clauses and in the `requires` and `ensures` of its callees. The twelve pairs are the ones built on a caller that does not reveal a predicate of its callee's contract: `opaque_rewrite` replaces `requires pos(x)` of `f` by `requires alt(x)` while B's new caller holds `requires pos(x)` and reveals `alt` in none of the ten; in the two `post_weaken` pairs the caller's `ensures need(r)` follows from the callee's new `ensures hi(r)` once `hi` is seen (`e1` ≤ `n`). Under the present rule those merges are correct programs, and they are no longer semantic conflicts.
- **Not the cache.** The registered truth check went through a cache written by a compiler with three unsound key reuses (ADR-0174 of lang-bmb). A cold proof with a build of the same source commit gives the same verdict as the registered row on all 192 pairs, and so does a cold proof with the fixed compiler. The three reuses concern struct fields, and the pair set has no type declaration.
- **Not the harness.** `semantic.py` generates the same bytes as on 2026-10-29 (the SHA-256 in both `MANIFEST`s), and the earlier compiler run today on those pairs gives the earlier counts.
- **With the fixed compiler** arm T decides all 192 pairs as in the registered run (146 accepted, 46 sent back, 0 failing merges let in), the text merge lets in the same 45, and arm F (the proof gate through one kept cache) accepts and sends back exactly the pairs T does: 0 of the 46 let in, none sent back falsely.
- What follows for the texts that name the figure: the README of `bench/trunk` says "58 expected" for the pair set (written from the earlier replay); with the compilers since 2026-11-08 the figure is 46. Two families no longer contain what they were built to contain: `opaque_rewrite` has no failing merge at all, so the set shows nothing about refinements that hold only through predicates a reader does not reveal.

## What was not verified

- **The registered binaries were not available.** The registered pair rows name binary `011ec226…` (built from `ce53503b`) and `supplementary-1` names `e4dd4335…` (built from `0cc69013`). Release builds of the same commits made here have other hashes (`aaf78893…`, `c55ff454…`); the build is not bit-reproducible across machines or paths. The comparisons above are with builds of the same source commits, and the verdicts on all 192 pairs agree with the registered rows.
- **The earlier replay is a table in a document, not rows.** Its 58 and 57 are read from the per-pair table at lang-bmb `faab1b8e`. The cold proofs here reproduce the 58 with that commit's compiler; the 57 of the text merge was not rerun with it (the arms of today's harness use commands that compiler has, but only the truth was run).
- **No timing was repeated.** Every cost figure is arithmetic on the committed rows: one run per history and cell, with the limits the result READMEs state (two machines in the registered trunk run, host variation of about 9% in absolute CPU between runs).
- **"Without the product build" is a subtraction**, not a measurement of a Rust workflow that only builds tests (S4).
- **The 95 proof-only catches** of S1 are not split into contract violations and annotation failures.
- **The BCB histories were not regenerated** and no BCB arm was rerun; `bench/bcb/MANIFEST` was not rechecked against regenerated histories.
- The pair runs are one run each. The CPU figures in `supplementary-2` are from a different machine than the registered run's and are not compared with it.
