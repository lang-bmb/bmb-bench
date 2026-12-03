# Trunk replay: the pair set with a cold truth check, the fixed compiler and arm F (2026-12-03)

The registered run (`../registered-1/pairs.jsonl`) replayed the pair set with arms T and G, a compiler in which three unsound reuses of the proof cache were later fixed (ADR-0174 of lang-bmb), and a truth check that went through one cache kept over the whole set. It found 46 pairs whose merge fails; an earlier replay of the same pair set (2026-10-29/30, in lang-bmb's history at `faab1b8e`, `dev-docs/experiments/commute/results.md`) had found 58. These rows are not registered verdicts. They answer three questions:

1. Does the registered count stand with the fixed compiler and a truth check that uses no cache?
2. What does arm F (the whole gate at every merge) do on the pair set, where the registered run did not have it?
3. Why 58 then and 46 now?

## What was run

- `pairs.jsonl`: the frozen pair set (192 pairs, SHA-256 `46068666…`, checked against `MANIFEST` before the run), arms T, G and F, the truth check without caches. Compiler lang-bmb `0cc69013`, release build, binary SHA-256 `c55ff454…` (in the header).
- `attribution/truth-<commit>.jsonl`: no arm. Each pair's base, A, B and definition-level merge proved without caches (`bmb verify SRC`) by a release build of lang-bmb `faab1b8e` (the earlier replay's commit), `2c2ac291` and `1aa7a52f` (a commit and its child, 2026-11-08) and `ce53503b` (the source commit of the registered run's binary). The header of each file has the commit and the binary's hash.
- Driver: `bench/trunk/pairs_supp.py` (this repository at `584a9646`; its SHA-256 is in each header as `driver`). The frozen files `trunk.py`, `judge.py`, `semantic.py` and `MANIFEST` are unchanged, and each header says `harness: frozen`.
- Machine: Intel Xeon at 2.30 GHz, 4 cores, for every row. One run of each file, no repeat, none cut and continued.
- `table.txt` is the output of `trunk.py table pairs.jsonl`, unedited (its verdict lines say they are not a verdict). `families.txt` is the output of `pairs_supp.py families` over the five files.

### What the driver changes, and what it does not

`trunk.py pairs` has no option for the truth check and no arm F, and it is frozen. `pairs_supp.py` is a separate file that imports it:

- **Arms T and G are `trunk.pair_rows`, called as it is.** The only thing replaced is the object that answers "does this tree prove": `trunk.py pairs` passes one that runs `bmb verify --cache` on a cache kept over the set; the driver passes one that runs `bmb verify` without a cache. T's own cache (`t-cache`, through which it re-proves conflict readers) is as registered.
- **Arm F** on a two-commit trunk: the trunk is at A, which entered through the gate, so the arm's kept cache holds A; then B's definition-level merge is gated through the same cache. The pair set has no tests and no driver program, so the gate is the proof alone, `bmb verify --cache C --stats S SRC`: the command `trunk.py run --f-gate verify` uses for F, not the B1 command of the registered cells (`bmb build`), which needs a `main`. The cache is kept over the 192 pairs, as T's is. The row is B's; the gate of A is in `head_gate` and not in `cpu`.
- No registered arm, row field, verdict line or frozen input changes. `python3 bench/trunk/trunk.py manifest` and `python3 bench/trunk/test_trunk.py` pass as before; `python3 bench/trunk/test_pairs_supp.py` tests the driver.

## Result

| Rows | Compiler | Truth | Merges that fail | T lets in | F lets in | G lets in |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `../registered-1/pairs.jsonl` | `ce53503b` (binary `011ec226…`) | through a kept cache | 46 | 0 | not run | 45 |
| `pairs.jsonl` | `0cc69013` | cold | 46 | 0 | 0 | 45 |

1. **The registered count stands.** With the fixed compiler and a cold truth check the same 46 pairs fail; the verdict on the merge is equal to the registered row's on all 192 pairs. T decides all 192 as in the registered run (85 `independent`, 61 `reproved`, 46 `reproof-failed`), lets in none of the 46 and sends back none whose merge proves. The text merge (G) lets in the same 45.
2. **F stops the same 46.** F accepts 146 pairs and sends back 46 (`gate-failed`), the same pairs as T, with no failing merge let in and no false send-back. Its gate through the kept cache agrees with the cold proof on every pair. CPU over the set: T 22.9 s, F 7.4 s (plus 9.0 s for the gates of A), G 0.2 s; 192 small two-commit trunks at N = 100, not a cost comparison of the arms.
3. **58 became 46 at lang-bmb `1aa7a52f`.** Cold proofs of the merges:

   | Compiler (lang-bmb) | Merges that fail | `opaque_rewrite` | `post_weaken` | The other ten families |
   | --- | ---: | ---: | ---: | ---: |
   | `faab1b8e` (2026-10-30) | 58 | 10 | 6 | 42 |
   | `2c2ac291` (2026-11-08) | 58 | 10 | 6 | 42 |
   | `1aa7a52f` (2026-11-08, child of `2c2ac291`) | 46 | 0 | 4 | 42 |
   | `ce53503b` (2026-12-02) | 46 | 0 | 4 | 42 |
   | `0cc69013` (2026-12-02, `pairs.jsonl`) | 46 | 0 | 4 | 42 |

   `1aa7a52f` implements the default proof context (ADR-0095 of lang-bmb, in the form ADR-0096 gives it): a proof sees, without `#[uses]`, the bodies of the `spec fn`s named in the definition's own clauses and in its callees' `requires` and `ensures`. The twelve merges that failed before and prove since (pairs 32, 33, 35, 36, 39, 40, 41, 43, 44, 46 of `opaque_rewrite`; 65 and 66 of `post_weaken`) are the ones whose caller did not reveal a predicate of its callee's changed contract. They are correct programs under the present rule. The base, A and B of every pair prove with all five compilers.

   The cache is not the cause: `ce53503b` cold gives the registered verdict on all 192 pairs. The harness is not the cause: the generated set has the SHA-256 the earlier harness recorded, and the earlier compiler on today's driver gives the earlier per-pair verdicts (all 192 equal to the earlier table's).

## Limits

- One run per file.
- The compilers are builds made for this run. The binary hashes differ from those of the registered run (`011ec226…` for `ce53503b`) and of `../supplementary-1/` (`e4dd4335…` for `0cc69013`), which were built elsewhere from the same commits; the build is not bit-reproducible across machines. What is compared is the source commit.
- With the older compilers only the proofs were run, not the arms: the 57 of the earlier replay's text merge is read from its table, not reproduced.
- F on the pairs is the proof gate (`verify`), not the B1 command; the pair set has no executable to build and no tests to run.
- The pair set is generated, with families built to contain semantic conflicts; its share of failing merges is not a rate (README of `bench/trunk`). Since `1aa7a52f` the family `opaque_rewrite` contains no failing merge, so the set no longer tests a refinement that holds only through predicates the reader does not reveal.
- The four attribution files were written by four processes running at the same time; they hold verdicts and no cost. `pairs.jsonl` ran alone, with no build and no other measurement on the machine.
