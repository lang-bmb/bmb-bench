# Recomputed from the committed rows

Output of `python3 bench/recheck-2026-12/recheck.py`. Rows: `bench/bcb/results/2a14e/rows/`, `bench/trunk/results/`.

## BCB: planted defects by what caught them (N = 1,000)

Columns are counts of planted defects. `proof`: the proof gate failed. `B1 output only`: the proof passed and the output of a selected remaining test differed from the plan's value. `B1` = `proof` + `B1 output only`.

| History | planted | proof | B1 output only | B1 | B0 | R0 | R1 | R2 | B1 not R0 | of them output only | of them proof | B1 not R2 | R0 not R2 | R2 not B1 | R0 not B1 | R0 not proof |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-heavy-1k` | 804 | 273 | 91 | 364 | 368 | 239 | 239 | 236 | 125 | 91 | 34 | 128 | 3 | 0 | 0 | 0 |
| `contract-heavy-1k` | 866 | 291 | 69 | 360 | 373 | 278 | 278 | 274 | 82 | 69 | 13 | 86 | 4 | 0 | 0 | 0 |
| `body-only-1k` | 722 | 231 | 120 | 351 | 351 | 183 | 183 | 183 | 168 | 120 | 48 | 168 | 0 | 0 | 0 | 0 |
| **all** | 2392 | 795 | 280 | 1075 | 1092 | 700 | 700 | 693 | 375 | 280 | 95 | 382 | 7 | 0 | 0 | 0 |

## BCB: cumulative CPU by component (seconds, user + sys; warm rows, 0 events)

Rust (one replay serves R0, R1, R2): `cargo build` (the product), `cargo test --no-run` (the test build), then the test executable under each selection. B1: one command, `bmb build --cache` (proof gate and executable of the remaining tests together; the rows do not hold them apart), then that executable.

| History | Rust product build | Rust test build | run R0 | run R1 | run R2 | C_R0 | C_R1 | C_R2 | B1 proof + build | B1 run | C_B1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-only-1k` | 348.6 | 855.8 | 61.8 | 36.6 | 3.2 | 1,266.2 | 1,240.9 | 1,207.6 | 487.2 | 1.2 | 488.4 |
| `body-heavy-1k` | 370.7 | 971.2 | 66.4 | 39.4 | 3.1 | 1,408.3 | 1,381.2 | 1,345.0 | 515.0 | 1.2 | 516.1 |
| `contract-heavy-1k` | 380.4 | 1,011.8 | 68.8 | 40.5 | 3.3 | 1,461.0 | 1,432.7 | 1,395.5 | 482.2 | 1.1 | 483.3 |
| `body-heavy-1k-depth2` | 291.7 | 768.8 | 47.8 | 28.5 | 2.1 | 1,108.4 | 1,089.0 | 1,062.7 | 391.7 | 1.0 | 392.7 |
| `body-heavy-1k-depth6` | 292.2 | 776.6 | 52.1 | 31.3 | 2.8 | 1,120.8 | 1,100.0 | 1,071.5 | 411.3 | 1.0 | 412.4 |
| `body-only-10k` | 2,930.2 | 7,899.4 | 481.3 | 288.0 | 6.1 | 11,310.9 | 11,117.6 | 10,835.7 | 7,523.0 | 1.2 | 7,524.2 |
| `body-heavy-10k` | 3,644.3 | 9,656.5 | 491.1 | 295.3 | 6.0 | 13,791.8 | 13,596.1 | 13,306.8 | 7,641.1 | 1.2 | 7,642.2 |
| `contract-heavy-10k` | 4,441.4 | 11,584.7 | 535.7 | 314.2 | 6.6 | 16,561.8 | 16,340.3 | 16,032.7 | 7,946.0 | 1.2 | 7,947.2 |

Ratios C_B1 / C_Rust. "No product build": Rust's `cargo build` taken out of C_Rust (B1 has no separate product build to take out). Shares are of C_R0, C_R1, C_R2 (test run) and of C_R1 (builds).

| History | B1/R0 | B1/R1 | B1/R2 | B1/R0, no product build | B1/R1, no product build | B1/R2, no product build | R0 run share | R1 run share | R2 run share | product build share of C_R1 | test build share of C_R1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-only-1k` | 0.386 | 0.394 | 0.404 | 0.532 | 0.547 | 0.569 | 4.88% | 2.95% | 0.26% | 28.1% | 69.0% |
| `body-heavy-1k` | 0.367 | 0.374 | 0.384 | 0.497 | 0.511 | 0.530 | 4.72% | 2.85% | 0.23% | 26.8% | 70.3% |
| `contract-heavy-1k` | 0.331 | 0.337 | 0.346 | 0.447 | 0.459 | 0.476 | 4.71% | 2.82% | 0.24% | 26.6% | 70.6% |
| `body-heavy-1k-depth2` | 0.354 | 0.361 | 0.370 | 0.481 | 0.493 | 0.509 | 4.32% | 2.61% | 0.20% | 26.8% | 70.6% |
| `body-heavy-1k-depth6` | 0.368 | 0.375 | 0.385 | 0.498 | 0.510 | 0.529 | 4.64% | 2.84% | 0.26% | 26.6% | 70.6% |
| `body-only-10k` | 0.665 | 0.677 | 0.694 | 0.898 | 0.919 | 0.952 | 4.26% | 2.59% | 0.06% | 26.4% | 71.1% |
| `body-heavy-10k` | 0.554 | 0.562 | 0.574 | 0.753 | 0.768 | 0.791 | 3.56% | 2.17% | 0.05% | 26.8% | 71.0% |
| `contract-heavy-10k` | 0.480 | 0.486 | 0.496 | 0.656 | 0.668 | 0.686 | 3.23% | 1.92% | 0.04% | 27.2% | 70.9% |

With the four toolchain events (the cold measurement in place of the warm one at the four event commits):

| History | C_R1 | C_R2 | C_B1 | B1/R1 | B1/R2 | B1/R1, no product build | B1/R2, no product build |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-only-1k` | 1,257.0 | 1,223.6 | 512.1 | 0.407 | 0.419 | 0.566 | 0.588 |
| `body-heavy-1k` | 1,397.9 | 1,361.7 | 542.5 | 0.388 | 0.398 | 0.530 | 0.550 |
| `contract-heavy-1k` | 1,450.4 | 1,413.2 | 507.9 | 0.350 | 0.359 | 0.477 | 0.494 |
| `body-heavy-1k-depth2` | 1,101.6 | 1,075.3 | 415.5 | 0.377 | 0.386 | 0.515 | 0.532 |
| `body-heavy-1k-depth6` | 1,113.2 | 1,084.7 | 430.8 | 0.387 | 0.397 | 0.527 | 0.546 |
| `body-only-10k` | 11,212.5 | 10,930.6 | 7,922.3 | 0.707 | 0.725 | 0.959 | 0.993 |
| `body-heavy-10k` | 13,679.4 | 13,390.2 | 8,010.7 | 0.586 | 0.598 | 0.800 | 0.823 |
| `contract-heavy-10k` | 16,425.7 | 16,118.1 | 8,338.0 | 0.508 | 0.517 | 0.697 | 0.715 |

## Trunk replay: cumulative CPU by component (seconds; N = 1,000, 1,000 commits per cell)

T: `reads` + `weaken` + `reprove` (the verdict), `seed` (the commit's own proof into the cache), `build` (the B1 command on the accepted head). F, FQ: `gate` (the B1 command: proof and executable in one) and the remaining tests. G, Q: `git merge-file`, `cargo build` (product), `cargo test --no-run` (test build), the selected tests.

### `registered-1`

| Cell | Arm | Components | Total |
| --- | --- | --- | ---: |
| `body-heavy-1k-w1` | T | verdict 777.0; seed proof 339.2; build 480.2 | 1,596.4 |
| `body-heavy-1k-w1` | F | proof + build 506.0; test run 1.2 | 507.2 |
| `body-heavy-1k-w1` | FQ | proof + build 504.8; test run 1.2 | 506.0 |
| `body-heavy-1k-w1` | G | merge 0.1; product build 374.9; test build 975.8; test run 3.1 | 1,354.0 |
| `body-heavy-1k-w1` | Q | merge 0.1; product build 376.8; test build 984.0; test run 3.2 | 1,364.1 |
| `body-heavy-1k-w2` | T | verdict 776.0; seed proof 340.2; build 482.3 | 1,598.5 |
| `body-heavy-1k-w2` | F | proof + build 504.0; test run 1.2 | 505.2 |
| `body-heavy-1k-w2` | FQ | proof + build 270.0; test run 0.6 | 270.6 |
| `body-heavy-1k-w2` | G | merge 0.3; product build 374.5; test build 984.4; test run 3.2 | 1,362.4 |
| `body-heavy-1k-w2` | Q | merge 0.3; product build 200.0; test build 541.7; test run 2.0 | 744.0 |
| `body-heavy-1k-w4` | T | verdict 763.5; seed proof 337.4; build 478.2 | 1,579.2 |
| `body-heavy-1k-w4` | F | proof + build 495.1; test run 1.2 | 496.4 |
| `body-heavy-1k-w4` | FQ | proof + build 143.8; test run 0.3 | 144.1 |
| `body-heavy-1k-w4` | G | merge 0.5; product build 365.3; test build 975.1; test run 3.2 | 1,344.1 |
| `body-heavy-1k-w4` | Q | merge 0.5; product build 106.9; test build 301.2; test run 1.3 | 409.9 |
| `body-heavy-1k-w8` | T | verdict 801.5; seed proof 362.3; build 511.3 | 1,675.2 |
| `body-heavy-1k-w8` | F | proof + build 520.0; test run 1.3 | 521.3 |
| `body-heavy-1k-w8` | FQ | proof + build 88.3; test run 0.2 | 88.4 |
| `body-heavy-1k-w8` | G | merge 1.0; product build 381.9; test build 1,022.1; test run 3.4 | 1,408.4 |
| `body-heavy-1k-w8` | Q | merge 1.0; product build 64.9; test build 180.9; test run 0.9 | 247.7 |
| `body-heavy-1k-w16` | T | verdict 787.9; seed proof 365.2; build 513.9 | 1,666.9 |
| `body-heavy-1k-w16` | F | proof + build 502.5; test run 1.3 | 503.8 |
| `body-heavy-1k-w16` | FQ | proof + build 54.7; test run 0.1 | 54.8 |
| `body-heavy-1k-w16` | G | merge 1.7; product build 364.1; test build 979.5; test run 3.3 | 1,348.6 |
| `body-heavy-1k-w16` | Q | merge 1.8; product build 39.8; test build 105.6; test run 0.7 | 147.9 |
| `contract-heavy-1k-w1` | T | verdict 828.5; seed proof 366.7; build 517.4 | 1,712.6 |
| `contract-heavy-1k-w1` | F | proof + build 541.8; test run 1.4 | 543.2 |
| `contract-heavy-1k-w1` | FQ | proof + build 544.0; test run 1.4 | 545.5 |
| `contract-heavy-1k-w1` | G | merge 0.1; product build 404.3; test build 1,112.9; test run 3.9 | 1,521.3 |
| `contract-heavy-1k-w1` | Q | merge 0.1; product build 406.3; test build 1,114.1; test run 3.8 | 1,524.4 |
| `contract-heavy-1k-w2` | T | verdict 770.9; seed proof 337.0; build 474.9 | 1,582.8 |
| `contract-heavy-1k-w2` | F | proof + build 496.8; test run 1.3 | 498.2 |
| `contract-heavy-1k-w2` | FQ | proof + build 266.1; test run 0.7 | 266.8 |
| `contract-heavy-1k-w2` | G | merge 0.2; product build 368.5; test build 1,025.9; test run 3.5 | 1,398.2 |
| `contract-heavy-1k-w2` | Q | merge 0.3; product build 197.2; test build 559.1; test run 2.2 | 758.7 |
| `contract-heavy-1k-w4` | T | verdict 748.2; seed proof 329.8; build 462.4 | 1,540.5 |
| `contract-heavy-1k-w4` | F | proof + build 475.1; test run 1.3 | 476.4 |
| `contract-heavy-1k-w4` | FQ | proof + build 140.4; test run 0.3 | 140.8 |
| `contract-heavy-1k-w4` | G | merge 0.6; product build 352.8; test build 987.9; test run 3.4 | 1,344.6 |
| `contract-heavy-1k-w4` | Q | merge 0.6; product build 104.9; test build 303.3; test run 1.4 | 410.1 |
| `contract-heavy-1k-w8` | T | verdict 603.3; seed proof 271.9; build 377.3 | 1,252.5 |
| `contract-heavy-1k-w8` | F | proof + build 372.8; test run 1.0 | 373.8 |
| `contract-heavy-1k-w8` | FQ | proof + build 63.5; test run 0.1 | 63.7 |
| `contract-heavy-1k-w8` | G | merge 0.7; product build 276.9; test build 751.7; test run 2.5 | 1,031.7 |
| `contract-heavy-1k-w8` | Q | merge 0.6; product build 48.8; test build 136.7; test run 0.8 | 186.9 |
| `contract-heavy-1k-w16` | T | verdict 548.7; seed proof 253.3; build 346.0 | 1,148.1 |
| `contract-heavy-1k-w16` | F | proof + build 321.3; test run 0.8 | 322.1 |
| `contract-heavy-1k-w16` | FQ | proof + build 35.0; test run 0.1 | 35.1 |
| `contract-heavy-1k-w16` | G | merge 0.8; product build 233.0; test build 621.5; test run 2.0 | 857.4 |
| `contract-heavy-1k-w16` | Q | merge 0.7; product build 26.9; test build 72.3; test run 0.5 | 100.5 |

| Cell | Cheapest arms | C_BMB/C_Rust | no product build | C_F/C_G | C_F/C_G, no product build | G test run share | G product build share | G test build share |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-heavy-1k-w1` | FQ/G | 0.374 | 0.517 | 0.375 | 0.518 | 0.23% | 27.7% | 72.1% |
| `body-heavy-1k-w2` | FQ/Q | 0.364 | 0.498 | 0.371 | 0.511 | 0.24% | 27.5% | 72.3% |
| `body-heavy-1k-w4` | FQ/Q | 0.352 | 0.476 | 0.369 | 0.507 | 0.24% | 27.2% | 72.5% |
| `body-heavy-1k-w8` | FQ/Q | 0.357 | 0.484 | 0.370 | 0.508 | 0.24% | 27.1% | 72.6% |
| `body-heavy-1k-w16` | FQ/Q | 0.371 | 0.507 | 0.374 | 0.512 | 0.25% | 27.0% | 72.6% |
| `contract-heavy-1k-w1` | F/G | 0.357 | 0.486 | 0.357 | 0.486 | 0.25% | 26.6% | 73.2% |
| `contract-heavy-1k-w2` | FQ/Q | 0.352 | 0.475 | 0.356 | 0.484 | 0.25% | 26.4% | 73.4% |
| `contract-heavy-1k-w4` | FQ/Q | 0.343 | 0.461 | 0.354 | 0.480 | 0.25% | 26.2% | 73.5% |
| `contract-heavy-1k-w8` | FQ/Q | 0.341 | 0.461 | 0.362 | 0.495 | 0.24% | 26.8% | 72.9% |
| `contract-heavy-1k-w16` | FQ/Q | 0.349 | 0.477 | 0.376 | 0.516 | 0.24% | 27.2% | 72.5% |

### `supplementary-1`

| Cell | Arm | Components | Total |
| --- | --- | --- | ---: |
| `body-heavy-1k-w1` | F | proof + build 485.2; test run 1.2 | 486.4 |
| `body-heavy-1k-w1` | FQ | proof + build 488.9; test run 1.2 | 490.1 |
| `body-heavy-1k-w1` | G | merge 0.1; product build 359.8; test build 951.9; test run 3.2 | 1,315.0 |
| `body-heavy-1k-w1` | Q | merge 0.1; product build 362.2; test build 951.0; test run 3.2 | 1,316.5 |
| `body-heavy-1k-w8` | F | proof + build 479.5; test run 1.2 | 480.7 |
| `body-heavy-1k-w8` | FQ | proof + build 81.6; test run 0.2 | 81.8 |
| `body-heavy-1k-w8` | G | merge 0.9; product build 352.2; test build 931.8; test run 3.2 | 1,288.0 |
| `body-heavy-1k-w8` | Q | merge 0.9; product build 61.1; test build 166.5; test run 0.9 | 229.4 |
| `contract-heavy-1k-w1` | F | proof + build 515.1; test run 1.3 | 516.4 |
| `contract-heavy-1k-w1` | FQ | proof + build 515.3; test run 1.3 | 516.6 |
| `contract-heavy-1k-w1` | G | merge 0.1; product build 382.0; test build 1,024.9; test run 3.5 | 1,410.6 |
| `contract-heavy-1k-w1` | Q | merge 0.1; product build 381.6; test build 1,023.1; test run 3.5 | 1,408.3 |
| `contract-heavy-1k-w8` | F | proof + build 532.0; test run 1.3 | 533.3 |
| `contract-heavy-1k-w8` | FQ | proof + build 90.8; test run 0.2 | 91.0 |
| `contract-heavy-1k-w8` | G | merge 0.9; product build 382.2; test build 1,030.2; test run 3.5 | 1,416.8 |
| `contract-heavy-1k-w8` | Q | merge 0.9; product build 67.6; test build 186.4; test run 1.0 | 256.0 |

| Cell | Cheapest arms | C_BMB/C_Rust | no product build | C_F/C_G | C_F/C_G, no product build | G test run share | G product build share | G test build share |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-heavy-1k-w1` | F/G | 0.370 | 0.509 | 0.370 | 0.509 | 0.24% | 27.4% | 72.4% |
| `body-heavy-1k-w8` | FQ/Q | 0.357 | 0.486 | 0.373 | 0.514 | 0.25% | 27.3% | 72.3% |
| `contract-heavy-1k-w1` | F/Q | 0.367 | 0.503 | 0.366 | 0.502 | 0.25% | 27.1% | 72.7% |
| `contract-heavy-1k-w8` | FQ/Q | 0.356 | 0.483 | 0.376 | 0.515 | 0.25% | 27.0% | 72.7% |

## Trunk replay: decisions of T and F over the ten registered cells

| Cell | commits where T and F differ | T independent | T reproved | T sent-back write-overlap | T sent-back reproof-failed | T orphaned does-not-apply | T orphaned no-effect | T orphaned does-not-prove | F accepted | F sent-back write-overlap | F sent-back gate-failed | F sent-back tests-failed | F orphaned does-not-apply | F orphaned no-effect | F orphaned does-not-prove | failing merges offered | integration failures | Rust tests-failed or build-failed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `body-heavy-1k-w1` | 0 | 998 | 0 | 2 | 0 | 0 | 0 | 0 | 998 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `body-heavy-1k-w2` | 0 | 993 | 0 | 6 | 0 | 1 | 0 | 0 | 993 | 6 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `body-heavy-1k-w4` | 0 | 987 | 0 | 9 | 0 | 2 | 0 | 2 | 987 | 9 | 0 | 0 | 2 | 0 | 2 | 0 | 0 | 0 |
| `body-heavy-1k-w8` | 0 | 974 | 6 | 13 | 0 | 3 | 1 | 3 | 980 | 13 | 0 | 0 | 3 | 1 | 3 | 0 | 0 | 2 |
| `body-heavy-1k-w16` | 0 | 943 | 14 | 31 | 0 | 3 | 1 | 8 | 957 | 31 | 0 | 0 | 3 | 1 | 8 | 0 | 0 | 2 |
| `contract-heavy-1k-w1` | 0 | 986 | 9 | 2 | 0 | 2 | 1 | 0 | 995 | 2 | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 0 |
| `contract-heavy-1k-w2` | 0 | 971 | 12 | 8 | 0 | 4 | 5 | 0 | 983 | 8 | 0 | 0 | 4 | 5 | 0 | 0 | 0 | 0 |
| `contract-heavy-1k-w4` | 0 | 958 | 24 | 9 | 0 | 4 | 5 | 0 | 982 | 9 | 0 | 0 | 4 | 5 | 0 | 0 | 0 | 0 |
| `contract-heavy-1k-w8` | 0 | 925 | 42 | 16 | 0 | 5 | 11 | 1 | 967 | 16 | 0 | 0 | 5 | 11 | 1 | 0 | 0 | 2 |
| `contract-heavy-1k-w16` | 0 | 875 | 66 | 31 | 0 | 12 | 14 | 2 | 941 | 31 | 0 | 0 | 12 | 14 | 2 | 0 | 0 | 0 |
| **all** | 0 | 9610 | 173 | 127 | 0 | 36 | 38 | 16 | 9783 | 127 | 0 | 0 | 36 | 38 | 16 | 0 | 0 | 6 |

`failing merges offered`: over all five arms, rows of a commit that has a definition-level merge on that arm's trunk and whose merged tree fails the truth check. `integration failures`: accepted rows whose tree fails it, all five arms.

## Pair set: merges that fail the truth check, by family

Per file: the pairs whose definition-level merge fails the truth check, and how many of those each arm let in. The header fields name the compiler and the truth check.

| Rows | Compiler (lang-bmb) | Binary | Truth | Pair set SHA-256 | Pairs | Failing merges | Merge verdicts that differ from the earlier replay's | `body_vs_caller` | `independent` | `opaque_rewrite` | `post_strengthen` | `post_weaken` | `pre_narrow` | `pre_strengthen` | `pre_weaken` | `refine_vs_spec` | `remove_vs_call` | `spec_body` | `two_weakenings` |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| earlier replay (lang-bmb `faab1b8e`, `dev-docs/experiments/commute/results.md`) | faab1b8e |  | whole proof | 46068666 (its `MANIFEST`) | 192 | 58 | 0 | 0 | 0 | 10 | 0 | 6 | 4 | 6 | 0 | 6 | 16 | 4 | 6 |
| `registered-1/pairs.jsonl` | ce53503b | 011ec226 | cache | 46068666 | 192 | 46 | 12 | 0 | 0 | 0 | 0 | 4 | 4 | 6 | 0 | 6 | 16 | 4 | 6 |
| `supplementary-2/attribution/truth-1aa7a52f.jsonl` | 1aa7a52f | 957aff8b | cold | 46068666 | 192 | 46 | 12 | 0 | 0 | 0 | 0 | 4 | 4 | 6 | 0 | 6 | 16 | 4 | 6 |
| `supplementary-2/attribution/truth-2c2ac291.jsonl` | 2c2ac291 | a6c9dc86 | cold | 46068666 | 192 | 58 | 0 | 0 | 0 | 10 | 0 | 6 | 4 | 6 | 0 | 6 | 16 | 4 | 6 |
| `supplementary-2/attribution/truth-ce53503b.jsonl` | ce53503b | aaf78893 | cold | 46068666 | 192 | 46 | 12 | 0 | 0 | 0 | 0 | 4 | 4 | 6 | 0 | 6 | 16 | 4 | 6 |
| `supplementary-2/attribution/truth-faab1b8e.jsonl` | faab1b8e | 3d8212bb | cold | 46068666 | 192 | 58 | 0 | 0 | 0 | 10 | 0 | 6 | 4 | 6 | 0 | 6 | 16 | 4 | 6 |
| `supplementary-2/pairs.jsonl` | 0cc69013 | c55ff454 | cold | 46068666 | 192 | 46 | 12 | 0 | 0 | 0 | 0 | 4 | 4 | 6 | 0 | 6 | 16 | 4 | 6 |

| Rows | Arm | Accepted | Sent back | Failing merges | Failing merges let in | Sent back although the merge proves | CPU (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `registered-1/pairs.jsonl` | T | 146 | 46 | 46 | 0 | 0 | 28.7 |
| `registered-1/pairs.jsonl` | G | 191 | 1 | 46 | 45 | 0 | 0.3 |
| `supplementary-2/pairs.jsonl` | T | 146 | 46 | 46 | 0 | 0 | 22.9 |
| `supplementary-2/pairs.jsonl` | F | 146 | 46 | 46 | 0 | 0 | 7.4 |
| `supplementary-2/pairs.jsonl` | G | 191 | 1 | 46 | 45 | 0 | 0.2 |

Pairs of `supplementary-2/attribution/truth-1aa7a52f.jsonl` whose family and parameters are those of the earlier table: 192 of 192.

Pairs whose merge verdict differs between the earlier replay and `registered-1/pairs.jsonl`: 12 (failing then, proving now: 12; the reverse: 0).

| k | Family | Parameters | Earlier | Registered |
| --- | --- | --- | --- | --- |
| 32 | `opaque_rewrite` | `{"h": 648, "ha": 725, "reveal": "none"}` | fails | proves |
| 33 | `opaque_rewrite` | `{"h": 620, "ha": 847, "reveal": "pos"}` | fails | proves |
| 35 | `opaque_rewrite` | `{"h": 572, "ha": 572, "reveal": "none"}` | fails | proves |
| 36 | `opaque_rewrite` | `{"h": 101, "ha": 513, "reveal": "pos"}` | fails | proves |
| 39 | `opaque_rewrite` | `{"h": 507, "ha": 567, "reveal": "pos"}` | fails | proves |
| 40 | `opaque_rewrite` | `{"h": 638, "ha": 638, "reveal": "pos"}` | fails | proves |
| 41 | `opaque_rewrite` | `{"h": 843, "ha": 954, "reveal": "pos"}` | fails | proves |
| 43 | `opaque_rewrite` | `{"h": 773, "ha": 902, "reveal": "pos"}` | fails | proves |
| 44 | `opaque_rewrite` | `{"h": 461, "ha": 461, "reveal": "none"}` | fails | proves |
| 46 | `opaque_rewrite` | `{"h": 386, "ha": 438, "reveal": "pos"}` | fails | proves |
| 65 | `post_weaken` | `{"b_changes_caller": false, "e0": 372, "e1": 552, "n": 789, "reveal_hi": false}` | fails | proves |
| 66 | `post_weaken` | `{"b_changes_caller": false, "e0": 282, "e1": 520, "n": 813, "reveal_hi": false}` | fails | proves |

| Rows | Against | Pairs whose merge verdict differs | Arms in both | Decisions of those arms that differ |
| --- | --- | ---: | ---: | ---: |
| `registered-1/pairs.jsonl` | `supplementary-2/attribution/truth-1aa7a52f.jsonl` | 0 | none |  |
| `registered-1/pairs.jsonl` | `supplementary-2/attribution/truth-2c2ac291.jsonl` | 12 | none |  |
| `registered-1/pairs.jsonl` | `supplementary-2/attribution/truth-ce53503b.jsonl` | 0 | none |  |
| `registered-1/pairs.jsonl` | `supplementary-2/attribution/truth-faab1b8e.jsonl` | 12 | none |  |
| `registered-1/pairs.jsonl` | `supplementary-2/pairs.jsonl` | 0 | T/G | 0 |
