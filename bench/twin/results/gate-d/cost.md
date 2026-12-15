# Gate D's rows in wall clock, requests and weighted tokens

Printed by `cost.py` from the rows beside it; `cost.py --check` compares. The judged condition `port-rename-both`: three runs, two arms, 72 tasks. A task's value in an arm is the median of its three runs; sums are over those task values. The weighted tokens are fresh input + 1.25 x cache written + R x cache read + 5 x output; the weights are not a price.

## Every task

**Wall clock (s)**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 40 | 373 | 531 | 0.70 | 0.77 |
| rename | 12 | 2,961 | 427 | 6.93 | 6.53 |
| swap | 8 | 2,599 | 271 | 9.60 | 8.00 |
| replay | 4 | 367 | 302 | 1.21 | 1.32 |
| history | 8 | 3,969 | 1,773 | 2.24 | 2.20 |
| all | 72 | 10,268 | 3,304 | 3.11 | 1.05 |

**Requests**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 40 | 122 | 198 | 0.62 | 0.60 |
| rename | 12 | 26 | 40 | 0.65 | 0.67 |
| swap | 8 | 84 | 37 | 2.27 | 2.10 |
| replay | 4 | 48 | 38 | 1.26 | 1.57 |
| history | 8 | 448 | 302 | 1.48 | 1.46 |
| all | 72 | 728 | 615 | 1.18 | 0.75 |

**Weighted tokens, cache read x 0.1**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 40 | 316,759 | 1,443,458 | 0.22 | 0.19 |
| rename | 12 | 58,899 | 64,295 | 0.92 | 0.97 |
| swap | 8 | 938,354 | 102,988 | 9.11 | 8.91 |
| replay | 4 | 849,988 | 554,201 | 1.53 | 2.76 |
| history | 8 | 8,747,335 | 5,533,412 | 1.58 | 1.58 |
| all | 72 | 10,911,335 | 7,698,355 | 1.42 | 0.56 |

**Weighted tokens, cache read x 0.25**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 40 | 355,238 | 1,519,015 | 0.23 | 0.21 |
| rename | 12 | 63,745 | 74,054 | 0.86 | 0.89 |
| swap | 8 | 998,192 | 112,298 | 8.89 | 8.48 |
| replay | 4 | 938,258 | 617,294 | 1.52 | 2.87 |
| history | 8 | 9,859,837 | 6,098,774 | 1.62 | 1.61 |
| all | 72 | 12,215,270 | 8,421,435 | 1.45 | 0.56 |

**Tokens, input + output (gate D)**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 40 | 434,892 | 1,503,385 | 0.29 | 0.29 |
| rename | 12 | 66,208 | 91,573 | 0.72 | 0.76 |
| swap | 8 | 940,970 | 118,867 | 7.92 | 5.76 |
| replay | 4 | 1,137,794 | 792,841 | 1.44 | 3.42 |
| history | 8 | 12,940,941 | 7,669,575 | 1.69 | 1.66 |
| all | 72 | 15,520,805 | 10,176,241 | 1.53 | 0.57 |

## Successful runs only

Per task and arm, the median over the runs that succeeded; a task is left out when either arm has no successful run.

**Wall clock (s)**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 33 | 310 | 420 | 0.74 | 0.85 |
| rename | 12 | 2,961 | 427 | 6.93 | 6.53 |
| swap | 8 | 2,599 | 271 | 9.60 | 8.00 |
| replay | 1 | 57 | 42 | 1.36 | 1.36 |
| history | 2 | 887 | 425 | 2.09 | 2.07 |
| all | 56 | 6,813 | 1,585 | 4.30 | 1.05 |

**Requests**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 33 | 101 | 160 | 0.63 | 0.75 |
| rename | 12 | 26 | 40 | 0.65 | 0.67 |
| swap | 8 | 84 | 37 | 2.27 | 2.10 |
| replay | 1 | 10 | 4 | 2.50 | 2.50 |
| history | 2 | 122 | 76 | 1.60 | 1.60 |
| all | 56 | 342 | 316 | 1.08 | 0.75 |

**Weighted tokens, cache read x 0.1**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 33 | 276,577 | 1,108,852 | 0.25 | 0.19 |
| rename | 12 | 58,899 | 64,295 | 0.92 | 0.97 |
| swap | 8 | 938,354 | 102,988 | 9.11 | 8.91 |
| replay | 1 | 151,250 | 35,936 | 4.21 | 4.21 |
| history | 2 | 2,212,864 | 1,234,272 | 1.79 | 1.79 |
| all | 56 | 3,637,944 | 2,546,344 | 1.43 | 0.49 |

**Weighted tokens, cache read x 0.25**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 33 | 308,827 | 1,167,810 | 0.26 | 0.21 |
| rename | 12 | 63,745 | 74,054 | 0.86 | 0.89 |
| swap | 8 | 998,192 | 112,298 | 8.89 | 8.48 |
| replay | 1 | 164,832 | 38,006 | 4.34 | 4.34 |
| history | 2 | 2,563,867 | 1,328,228 | 1.93 | 1.92 |
| all | 56 | 4,099,463 | 2,720,396 | 1.51 | 0.49 |

**Tokens, input + output (gate D)**

| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- |
| comprehension | 33 | 373,329 | 1,158,751 | 0.32 | 0.28 |
| rename | 12 | 66,208 | 91,573 | 0.72 | 0.76 |
| swap | 8 | 940,970 | 118,867 | 7.92 | 5.76 |
| replay | 1 | 196,892 | 38,545 | 5.11 | 5.11 |
| history | 2 | 3,720,112 | 1,473,870 | 2.52 | 2.50 |
| all | 56 | 5,297,512 | 2,881,606 | 1.84 | 0.53 |

## Per session: tool calls and tool errors (medians over the sessions, every run)

| Kind | Sessions per arm | Tool calls, `bmb` | Tool calls, `rust` | Tool errors, `bmb` | Tool errors, `rust` | Sessions with an error, `bmb` | Sessions with an error, `rust` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| comprehension | 120 | 2.0 | 5.0 | 0.0 | 0.0 | 0 | 1 |
| rename | 36 | 1.0 | 3.0 | 0.0 | 0.0 | 2 | 0 |
| swap | 24 | 13.0 | 6.0 | 1.0 | 0.0 | 21 | 1 |
| replay | 12 | 19.0 | 15.0 | 1.0 | 1.0 | 12 | 7 |
| history | 24 | 73.5 | 59.5 | 6.0 | 2.0 | 24 | 22 |
| all | 216 | 2.0 | 5.0 | 0.0 | 0.0 | 59 | 31 |

## The control condition (`port`, run 1, the 20 refactoring tasks, no rename tool)

| Measure | Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |
| --- | --- | --- | --- | --- | --- | --- |
| Wall clock (s) | rename | 12 | 1,711 | 366 | 4.68 | 5.93 |
| Wall clock (s) | swap | 8 | 2,453 | 257 | 9.53 | 9.81 |
| Wall clock (s) | all | 20 | 4,164 | 623 | 6.68 | 6.93 |
| Requests | rename | 12 | 101 | 45 | 2.24 | 2.00 |
| Requests | swap | 8 | 103 | 37 | 2.78 | 2.90 |
| Requests | all | 20 | 204 | 82 | 2.49 | 2.17 |
| Weighted tokens, cache read x 0.1 | rename | 12 | 1,179,397 | 103,110 | 11.44 | 9.91 |
| Weighted tokens, cache read x 0.1 | swap | 8 | 1,262,829 | 105,980 | 11.92 | 13.31 |
| Weighted tokens, cache read x 0.1 | all | 20 | 2,442,225 | 209,090 | 11.68 | 10.72 |
| Weighted tokens, cache read x 0.25 | rename | 12 | 1,240,296 | 111,350 | 11.14 | 9.36 |
| Weighted tokens, cache read x 0.25 | swap | 8 | 1,334,284 | 113,330 | 11.77 | 12.58 |
| Weighted tokens, cache read x 0.25 | all | 20 | 2,574,580 | 224,679 | 11.46 | 10.25 |
| Tokens, input + output (gate D) | rename | 12 | 1,060,849 | 108,081 | 9.82 | 7.77 |
| Tokens, input + output (gate D) | swap | 8 | 1,193,108 | 109,192 | 10.93 | 9.46 |
| Tokens, input + output (gate D) | all | 20 | 2,253,957 | 217,273 | 10.37 | 8.51 |
