# bmb-bench

The measurement apparatus of the [BMB language](https://github.com/lang-bmb/lang-bmb): benchmark harnesses,
frozen task sets, raw result rows and the measurement reports that judge them.

BMB's claims are written only where a measurement backs them, including the claims a measurement refuted.
This repository is where those measurements can be read, checked and run again.

## Layout

| Path | What it holds |
| --- | --- |
| `bench/<set>/` | one directory per benchmark or task set: runner, judge, reference and weak solutions, tasks and prompts. [`bench/README.md`](bench/README.md) lists them |
| `bench/<set>/MANIFEST` | the frozen files of a set with their SHA-256. A frozen file is never edited; a changed set is a new set |
| `bench/<set>/results/` | result rows, one JSON object per session (`*.jsonl`), as the harness wrote them, and for some runs the session records (`*.sessions/<task>.json.gz`: every tool call and model request) |
| `bench/conditions/` | reports that two commits' harnesses are the same instrument (`bench/condition.py`) |
| `bench/SOURCE` | where `bench/` came from, and which files changed here since |
| `reports/` | the measurement reports: conditions, tables, verdict, limits. Being translated; see [`reports/README.md`](reports/README.md) |
| `scripts/` | the check of this repository and the import from `lang-bmb` |

`bench/` was moved here from `lang-bmb` at commit `6bbf72cb` (its ADR-0147) and keeps the directory name and
the layout it had there: the harnesses refer to each other by those paths, and 70 of them are frozen. Some of
the text in it is Korean and stays so, because it is frozen or is data: the task statements and prompts of
some frozen sets (changing them would change the set), the comments and the printed table labels of frozen
harnesses, the tests and check jobs that match those labels, text that generators write into frozen sets, and
the subjects of the replayed commits in `bench/twin`. Everything else is English.

Some result directories and scripts carry the label a measurement was planned under (`bench/twin/results/3p-17/`,
`bench/bnb/results/3a06/`, `bench/twin/run_3p05a.sh`, the `task` field of `bench/waiting.json`). Such a label
only names the measurement; the README beside the rows says what was measured.

## Reading the data

- A frozen set is data, not documentation.
- A result row is what the harness wrote at the time. One change was made before publication: the host name
  of the model gateway the measurements ran through reads `<gateway>` (as in `https://<gateway>/openai/v1`),
  in the result rows and inside the session records. It appeared in the error messages of failed requests.
  Nothing else in a row was edited, and no frozen file held the name. `scripts/import_bench.py` is the whole
  transformation, and `scripts/import_bench.py --check` proves that `bench/` is `lang-bmb`'s tree with it
  applied.
- Results are first attempts, without retries, on frozen tasks and prompts.
- **The `commit` and `lang_bmb_commit` fields of a row.** Rows written before the move (every row imported
  with `bench/`) have `commit` only, and it names a commit of `lang-bmb`, which then held the compiler, the
  harness and the sets together: for those rows `commit` is the compiler's commit too. From this repository
  on, `commit` is a commit of `bmb-bench` (the harness and the sets), and the compiler's commit is the new
  field `lang_bmb_commit`, taken from the checkout `LANG_BMB` names. The frozen harnesses could not be edited
  to say so: the `brb` family gets `lang_bmb_commit` in its header and summary rows through the shared
  `condition_fields`, but `bench/review/harness.py` and `bench/bcb/bcb.py` write only `commit`, and the tables
  that the frozen harnesses print still label the `commit` field with the Korean for "compiler commit". Read
  that label as the `commit` field described here; for rows of those two harnesses written after the move,
  the compiler's commit has to be recorded with the run. The summary table of `bench/m1/harness.py`, which is
  not frozen, labels it "Commit (`commit` field)".

## Running it

The harnesses need Python 3 (standard library only), the BMB compiler and its Z3, and for the Rust arms a
Rust toolchain. The compiler comes from a checkout of `lang-bmb`:

```sh
scripts/check.sh quick                 # manifests, and the jobs that need no compiler (seconds)
scripts/check.sh /path/to/lang-bmb     # everything; or LANG_BMB=/path/to/lang-bmb scripts/check.sh
```

CI runs the full check on every push against `lang-bmb`'s main (`.github/workflows/check.yml`), and `lang-bmb`'s CI
runs it against each of its own pushes. Every night (`.github/workflows/nightly.yml`) the baseline benches are run
against safe Rust, failing when one takes more than 1.02 times the instructions (their times are recorded), build
times are recorded, and the pinned Verus release is run over the references and weak controls of `bench/bvb`.

`scripts/check.sh` is the one check, judged by its exit code:

1. every `MANIFEST` matches its files (`scripts/manifests.py check`);
2. `bench/` equals the transformed import of the commit `bench/SOURCE` names (`scripts/import_bench.py --check`);
3. the full check builds the compiler in the `lang-bmb` checkout (untracked `target/` there; nothing tracked
   is touched), prepares the proof cache of the compiler's BMB port that `bench/twin` starts from, and runs
   the bench jobs that `lang-bmb`'s own gate had at the move: the reference solution of every task must pass
   and the weak one must fail, with no model. This takes about a quarter of an hour on four cores;
4. the run must not leave or change a file in the tree.

Environment variables the harnesses read:

| Variable | Meaning |
| --- | --- |
| `BMB` | the compiler binary. `scripts/check.sh` sets it to `$LANG_BMB/target/debug/bmb` |
| `LANG_BMB` | the `lang-bmb` checkout, for what a harness needs besides the binary: product sources, git history, a build, the caches under its `target/` (`bench/lang_bmb.py`). A harness that needs it and does not find it says so |
| `BMB_GATEWAY` | for runs with a real model: the URL of a gateway serving the OpenAI-compatible API under `/openai/v1` and the Anthropic API under `/anthropic/v1`. `BMB_OPENAI_BASE_URL` and `BMB_ANTHROPIC_BASE_URL` give either base URL whole instead. No host is written in this repository, and no keys |

A real measurement is `bench/run_models.py` ([`bench/README.md`](bench/README.md)). It refuses to start on an
uncommitted tree, here or in the `lang-bmb` checkout, and each harness refuses a set that differs from its
`MANIFEST`.

## License

Licensed under either of

- Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE-APACHE) or <http://www.apache.org/licenses/LICENSE-2.0>)
- MIT license ([LICENSE-MIT](LICENSE-MIT) or <http://opensource.org/licenses/MIT>)

at your option. Task sets derived from other projects keep the licenses of their sources; see
[THIRD-PARTY.md](THIRD-PARTY.md).
