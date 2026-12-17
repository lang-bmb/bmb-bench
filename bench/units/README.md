# Units: the rows and scripts behind N1 and N2

lang-bmb's `docs/CLAIMS.md` ("Units") registers two numbers that are measured without a model: **N1**, the wall-clock from one edit to a verdict, and **N2**, the share of mutants the proof gate does not catch. This directory holds the scripts that measured the values that table cites and the rows they wrote. The lines and the refutation conditions are in `docs/CLAIMS.md`; nothing here sets or changes a line.

The scripts are standard-library Python. They take the compiler as `--bmb` and write one JSON row a line. Nothing here is frozen and nothing is a task set; the gate of this repository does not run them (they need a built compiler and, for N1, a machine with nothing else running).

## Files

| File | What it does |
| --- | --- |
| `ttv.py` | N1. `prepare` copies a program and proves it from nothing into a cache; `run` measures the floor (no edit) and then, for sites spread evenly over the program, one edit of a body (a statement added) or of a contract (a clause added), each run from a fresh copy of the cache; `table` prints the medians as multiples of the floor (it reads `.jsonl` and `.jsonl.gz`) |
| `ttv_type.py` | N1, the edit of a type declaration: the first two fields of a struct swapped, then only the fixes the compiler gives with its field-order diagnostics applied, so that the literals of that struct are in order again. Rows of kind `type+fix`; `ttv.py table` reads them |
| `mutants3.py` | N2. Every mutant `bmb mutate` makes of the named definitions (`port`) or of a package's executable functions (`package`), the whole program proved for each, and each mutant counted by where it is caught: the changed definition, only others, nowhere. `undecided` marks a mutant with no obligation refuted and some left undecided |
| `brun.py` | The compiler's own bounded run (`bmb verify --bounded-run`, an experimental branch) over the mutants `run.py` ran by hand: what it reports for each, and each reported input run again through `run.py`'s build and driver |
| `brun_pkg.py` | The same bounded run over every mutant of a package: each mutant's whole program proved once with `bmb verify --bounded-run`, and, of the mutants caught only as undecided, for how many a run reports an input |
| `closed.py` | The postcondition asked on closed inputs (a measuring command, `bmb dump closed`, on an experimental branch of lang-bmb): the mutants `brun_pkg.py` has as caught only as undecided are made again, the changed definition is run on enumerated inputs with every check kept, and for each input that came to its end the prover is asked, by probes written in the language's own text and proved with `bmb verify --def`, whether the values the run gave break the postcondition. Only a proved probe is read. `control` asks the same of the package without a mutant, where a violation is a defect of the method; `again` runs every mutant once more and compares |
| `bounded.py` | The mutants caught only as undecided, made again and proved with `--bounded-search`: whether the search gives a counterexample |
| `run.py` | The same mutants built with every runtime check and run on every short input: whether a check stops the run or the output breaks the postcondition (written out by hand as checking functions in this file). `drv_port.bmb` and `drv_pe.bmb` are the drivers it builds. The compiler has no such command; this is a measuring script |
| `selftest.py` | Whether the checking functions of `run.py` reject a wrong output: right outputs with one byte changed, cut or added must not be accepted |
| `results/` | The rows, below |

## Rows

All were measured in one cloud container (4 cores), each as the only job on it. "Compiler" is the lang-bmb commit of the release build that ran.

| File | Script | Measured (UTC) | Compiler | Material |
| --- | --- | --- | --- | --- |
| `2026-12-09-n1-body-contract.jsonl.gz` | `ttv.py run` | 2026-12-09 02:51 to 03:14 | `4775fbc1` | the port (`selfhost/*.bmb` of that commit, 3,416 definitions) |
| `2026-12-09-n1-type.jsonl.gz` | `ttv_type.py` | 2026-12-09 07:45 to 08:36 | `79d26c3a` | the port of `4775fbc1` (3,416 definitions; the ten sites its rows name are the sites of that tree) |
| `2026-12-12-n1-type-459aab5a.jsonl.gz` | `ttv_type.py`, floor 5 | 2026-12-12 03:50 to 04:34 | `459aab5a` | the same port of `4775fbc1`, the same ten sites |
| `2026-12-12-n1-type-a9d0b413.jsonl.gz` | `ttv_type.py`, floor 5 | 2026-12-12 05:20 to 06:25 | `a9d0b413` | the same |
| `2026-12-13-n1-type-7f4cf07e.jsonl.gz` | `ttv_type.py`, floor 5 | 2026-12-13 11:01 to 11:41 | `7f4cf07e` | the same |
| `2026-12-13-n1-type-8a39cd20.jsonl.gz` | `ttv_type.py`, floor 5 | 2026-12-13 11:42 to 12:20 | `8a39cd20` | the same. Its five floor runs spread by 0.71 s (0.21 of their median), outside the condition set before the run (0.5 s or 0.10): its multiple of the floor is not used |
| `2026-12-14-n1-type-c0814652.jsonl.gz` | `ttv_type.py`, floor 15 | 2026-12-14 01:14 to 01:53 | `c0814652` | the same |
| `2026-12-14-n1-type-4f289dee.jsonl.gz` | `ttv_type.py`, floor 15 | 2026-12-14 06:06 to 06:44 | `4f289dee` | the same. Its floor runs spread outside the condition: its multiple of the floor is not used |
| `2026-12-14-n1-type-df4119f1.jsonl.gz` | `ttv_type.py`, floor 15 | 2026-12-14 15:41 to 16:18 | `df4119f1` | the same, in another container (also 4 cores), as its first job after the build and the warming of the cache |
| `2026-12-15-n1-type-92394965.jsonl.gz` | `ttv_type.py`, floor 15 | 2026-12-15 11:09 to 11:46 | `92394965` | the same, in a new container (4 cores), after the build and the warming of the cache. Light commands that read and wrote text ran on the machine during the run |
| `2026-12-09-n2-port.jsonl` | `mutants3.py port` | 2026-12-09 | `79d26c3a` | the escape round trip of the port: the definitions of unit `incremental` that `escape_with` and `unescape` reach |
| `2026-12-09-n2-percent_encoding.jsonl` | `mutants3.py package` | 2026-12-09 | `79d26c3a`, gotgan `7b66221` | package `percent_encoding` of bmb-packages `84a4f8c` |
| `2026-12-11-n2-search-port.jsonl`, `-percent_encoding.jsonl` | `bounded.py run` | 2026-12-11 | `a9896f02` | the mutants of the two files above that were caught only as undecided |
| `2026-12-11-n2-run-port.jsonl`, `-percent_encoding.jsonl` | `run.py run` | 2026-12-11 | `d34ea05d` | the same mutants |
| `2026-12-16-brun-port.jsonl`, `-percent_encoding.jsonl` | `brun.py run` | 2026-12-16 01:17 to 01:29 | `79030cfc` (the experimental branch `claude/bounded-run-experiment`, not main) | the same mutants: the port of `79d26c3a`, package `percent_encoding` of bmb-packages `84a4f8c`. A second run right after gave the same output for all 84 |
| `2026-12-16-brun2-port.jsonl`, `-percent_encoding.jsonl` | `brun.py run` | 2026-12-16 06:22 to 06:52 | `94f65ac9` (the experimental branch, not main) | the same 84 mutants, after the branch was mended. Seen material: no line rests on it. A second run gave the same output for all 84 |
| `2026-12-16-brun2-semver.jsonl`, `-hex.jsonl`, `-siphash.jsonl` | `brun_pkg.py run` | 2026-12-16 06:52 to 12:31 | `94f65ac9` | every mutant `bmb mutate` makes of the three packages of bmb-packages `84a4f8c`, 1,355 in all; the 182 of `hex` could not be put into the source (`not applied`). A second run of the 361 caught only as undecided gave the same output for all of them |
| `2026-12-17-closed-semver.jsonl`, `-siphash.jsonl` | `closed.py run` | 2026-12-17 09:43 to 15:05 | `38667292` (an experimental branch, not main) | the 361 mutants of `semver` (214) and `siphash` (147) that the bounded run had as caught only as undecided, bmb-packages `84a4f8c`. Run as four shards side by side and put into one file per package; at most 512 inputs asked per definition, 20 minutes of wall per mutant (`time`) |
| `2026-12-17-closed-control-semver.jsonl`, `-control-siphash.jsonl` | `closed.py control` | 2026-12-17 15:06 to 16:06 | `38667292` | the two packages without a mutant, the first 64 inputs of each definition: no violation in either (42 and 17 definitions) |
| `2026-12-17-closed-again-semver.jsonl`, `-again-siphash.jsonl` | `closed.py again` | 2026-12-17 15:06 to 15:50 | `38667292` | the 361 mutants run once more: the same digest of the runs for all 361, and each of the 97 violations proved again |

The rows are as the scripts wrote them, with one exception in the first row of a file (`start` or `setup`): its `bmb` field held a path of the measuring machine and reads `<measuring machine>/<file name>` here, and its `prior` field, which names the rows a script started from, names the file in `results/` here. No other row was touched. The first file also holds 420 rows of kind `type`: the swap of two fields alone, which passed the type check at no site (a struct literal names its fields in declaration order), so that kind has no value and `ttv_type.py` was written.

## What the rows give

```
python3 bench/units/ttv.py table bench/units/results/2026-12-09-n1-body-contract.jsonl.gz
python3 bench/units/ttv.py table bench/units/results/2026-12-09-n1-type.jsonl.gz
python3 bench/units/mutants3.py table bench/units/results/2026-12-09-n2-port.jsonl bench/units/results/2026-12-09-n2-percent_encoding.jsonl
python3 bench/units/bounded.py table bench/units/results/2026-12-11-n2-search-*.jsonl
python3 bench/units/run.py table bench/units/results/2026-12-11-n2-run-*.jsonl
```

N1 (medians over ten sites, three runs a site; the multiple is against the floor of the same run):

| Rows | Floor | Kind | Median | Times the floor | Sites, least to most |
| --- | ---: | --- | ---: | ---: | --- |
| `2026-12-09-n1-body-contract` | 3.95 s | body | 4.06 s | 1.03 | 3.95 s to 4.23 s |
| | | contract | 5.84 s | 1.48 | 4.26 s to 12.24 s |
| `2026-12-09-n1-type` | 3.29 s | type declaration | 28.94 s | 8.81 | 3.96 s to 437.68 s |
| `2026-12-12-n1-type-459aab5a` | 3.68 s | type declaration | 23.83 s | 6.47 | 4.51 s to 372.41 s |
| `2026-12-12-n1-type-a9d0b413` | 3.69 s | type declaration | 40.57 s | 11.00 | 5.10 s to 540.42 s |
| `2026-12-13-n1-type-7f4cf07e` | 3.18 s | type declaration | 20.65 s | 6.49 | 3.84 s to 347.24 s |
| `2026-12-13-n1-type-8a39cd20` | 3.40 s (spread outside the condition) | type declaration | 18.74 s | not used (5.52) | 3.69 s to 336.21 s |
| `2026-12-14-n1-type-c0814652` | 3.44 s (15 runs) | type declaration | 19.49 s | 5.67 | 4.48 s to 323.15 s |
| `2026-12-14-n1-type-4f289dee` | 4.17 s (15 runs, spread outside the condition) | type declaration | 17.50 s | not used (4.20) | 4.10 s to 336.44 s |
| `2026-12-14-n1-type-df4119f1` | 3.43 s (15 runs) | type declaration | 17.30 s | 5.05 | 3.90 s to 316.80 s |
| `2026-12-15-n1-type-92394965` | 3.34 s (15 runs) | type declaration | 20.13 s | 6.02 | 4.59 s to 314.10 s |

The two files of 2026-12-12 were measured one after the other on the same machine, each compiler with a cache it warmed itself and one discarded run before the floor: `a9d0b413` is the compiler before `bmb verify` stopped searching a query's whole text for every declaration, `459aab5a` the one after. Values of different days are not compared in seconds (the same compiler and sites differed by a fifth or more between days); the multiple of the floor of the same run is what the unit reads.

The two files of 2026-12-13 were measured the same way, one after the other: `7f4cf07e` is the compiler before `bmb verify` stopped searching a definition's whole script for every base of its constants, `8a39cd20` the one after. The floor runs of the second spread by 0.71 s (3.11 s to 3.82 s), outside the condition written down before the run (at most 0.5 s, or at most 0.10 of the median), so its multiple is not a value of the unit and the run was not repeated. In seconds the median over the sites went from 20.65 s to 18.74 s, and nine of the ten sites took less time.

The file of 2026-12-14 has one compiler, `c0814652` (the one after the canonical text of a script was made by scanning bytes), and a condition on the floor written down before the run in place of the earlier one: the floor is run fifteen times, its value is the median, and the interquartile range must be at most 0.10 of the median. It was 0.14 s against 3.44 s (0.040; least 3.29 s, most 3.62 s). The new condition would also have passed the floor runs of `8a39cd20` the day before, which is why that run's multiple stays unused and only this run's is a value of the unit. The median over the sites less the floor is 16.05 s.

The second file of 2026-12-14 was measured later the same day on the same machine with `4f289dee` (the compiler after the relation between datatype declarations was read once per program), under the same condition. The floor runs spread from 3.62 s to 4.88 s: the interquartile range is 0.57 s against a median of 4.17 s (0.137), outside the condition (at most 0.10), so the multiple is not a value of the unit and the run was not repeated. In seconds the median over the sites went from 19.49 s to 17.50 s, and nine of the ten sites took less time (the longest, 323 s before, took 336 s).

The third file of 2026-12-14 was measured in a new container, as the first job on it after the release build and the warming of the cache, with `df4119f1` (the compiler after a counterexample's missing constants are asked for in a query of their own; that change does not touch a program with no failing obligation). The floor ran fifteen times from 3.15 s to 3.67 s: the interquartile range is 0.31 s against a median of 3.43 s (0.089), inside the condition (at most 0.10), so its multiple is a value of the unit: 5.05 times (17.30 s against 3.43 s; the median over the sites less the floor is 13.87 s). The line is 5 times. Before the run, a gate of another repository was started by mistake and stopped after about two minutes; the run began after the one-minute load average fell under 0.3.

The file of 2026-12-15 was measured in a new container with `92394965`, under the same condition, registered before the run as the last measurement of this value: the one change since `df4119f1` that could move it is that a proved obligation no longer looks for shadowed specification functions. The floor ran fifteen times from 3.09 s to 3.71 s: the interquartile range is 0.28 s against a median of 3.34 s (0.085), inside the condition, so its multiple is a value of the unit: 6.02 times (20.13 s against 3.34 s). The line is 5 times; the refutation condition (above 7 times) is not met. The expectation written before the run (4.3 to 5.1 times) was missed: the two sites the median lies between took 8.0 s and 32.3 s against 6.5 s and 27.6 s in the file before, while the floor and the two slowest sites were as fast or faster. One run does not separate the machine from the compiler, and the measurement is not repeated. During the run the machine also ran light commands that read and wrote text (no compiler, build or gate); the load column runs from 0.26 to 1.34, the same range as the file before.

N2:

| Material | Mutants | Caught in the changed definition | Caught only in others | Not caught | Caught only as undecided |
| --- | ---: | ---: | ---: | ---: | ---: |
| port (escape round trip) | 54 | 54 | 0 | 0 | 50 |
| `percent_encoding` | 76 | 74 | 0 | 2 (3%) | 34 |

The two mutants not caught were read and are equivalent to the original (that reading is not in the rows). Of the 84 caught only as undecided, `--bounded-search` gave a counterexample for none (class `silent`: 50 and 34). Run on every short input, all 84 violate the contract: a runtime check stops the run for 53 (29 and 24) and the output breaks the postcondition for 31 (21 and 10); the unmutated programs have no violation on the same inputs.

The compiler's own bounded run over the same 84 (`brun.py`, an experimental branch of lang-bmb at `79030cfc`; lines registered before the run): of the 53 mutants where a check stopped in the runs by hand, it reported **17** (the registered line was 51 or more, and fewer than 45 refutes the shape of the implementation). All 17 are of `percent_decode` (22 stopped by hand). The 50 mutants of the port were not run at all: the driver did not build in the whole port (a fault of the experimental build, read after the run), and the two of `percent_encode` are passed over because its precondition is a specification function. The five of `percent_decode` it missed need a hex digit among the input bytes, and the eight byte values it tries hold none. Each of the 20 inputs it reported stops again when run alone through `run.py`'s build and driver (0 not reproduced). One mutant had 63 inputs that used up their 1,000,000 steps. The run was not repeated with the build mended.

The bounded run again, mended (`94f65ac9`: the driver now builds in a program with a child process type, a byte is picked among sixteen values, constants and their neighbours come before the neighbours of the bounds), on material not seen before; the line was registered before the mend. Of the mutants of `semver`, `hex` and `siphash` that the proof catches only as undecided, it reported a stopping input for **51 of 361 (14.1%)**; the registered line was 80% and under 60% refutes. All 51 are of `semver`. Of the 310 others: in 152 (`semver`) the enumeration was cut at 4,096 inputs with none stopping, in 100 (`siphash`) the run went through and nothing stopped (the mutant gives a wrong value under wrapping arithmetic, and the obligation left undecided is a postcondition written with specification functions, which the run does not execute), and 58 were skipped (47 a precondition that cannot be run, 11 an argument type that cannot be enumerated). No mutant of `hex` entered the count. On the 84 seen before, the mended compiler reports 51 of the 53 that stopped by hand (17 before); that number is not a result, since the mend was made looking at them.

```sh
python3 bench/units/brun_pkg.py run --bmb BMB --dir PACKAGE_DIR --out rows.jsonl
python3 bench/units/brun_pkg.py table bench/units/results/2026-12-16-brun2-semver.jsonl bench/units/results/2026-12-16-brun2-hex.jsonl bench/units/results/2026-12-16-brun2-siphash.jsonl
```

## Running them

```
python3 bench/units/ttv.py prepare --bmb BMB --src DIR --work W
python3 bench/units/ttv.py run --bmb BMB --work W --out rows.jsonl [--per-kind 10] [--reps 3] [--floor 5]
python3 bench/units/ttv_type.py --bmb BMB --work W --out rows-type.jsonl [--per-kind 10] [--reps 3] [--floor 3]
python3 bench/units/mutants3.py package --bmb BMB --gotgan GOTGAN --dir PKG --out m.jsonl [--def PATH]
python3 bench/units/bounded.py run --bmb BMB --prior m.jsonl --out b.jsonl -- FILE..
python3 bench/units/run.py run --bmb BMB --material port|pe --prior b.jsonl --out r.jsonl -- FILE..
python3 bench/units/selftest.py
```

The head of each script says the rest. Things to know before a run:

- The cache `ttv.py prepare` makes is good only for the compiler that made it: measure a compiler with a cache it warmed itself.
- N1 is wall-clock. Run it alone on the machine; each row keeps the one-minute load average. Give the compiler an address-space limit (a wrapper script as `--bmb`): one site of the port takes minutes and gigabytes.
- `mutants3.py` and `run.py` build and run mutated programs, some of which allocate without end. The scripts limit the address space of what they start; do not run two of them at once.
- `run.py`'s inputs and checking functions are written for the two materials above (`--material port` and `pe`). For another material they have to be written again.
