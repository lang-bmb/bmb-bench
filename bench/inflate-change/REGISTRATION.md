# Registration: how often a model leaves a defect in a change of `inflate` (pilot, Rust only)

2026-12-27. Committed before any model run. Not changed after the first row; an addition goes to the end with its date.

## Question

A later comparison would give the same change to the same model twice: once in a proved BMB package, once in a Rust crate of the same structure with the same tests. It can only tell the two apart if the model leaves defects in Rust. **How large is the share of finished changes with a hidden defect, and what does one cost?**

This is a pilot. It decides whether the comparison is worth running and says nothing about BMB.

## Material

- `crate/`: decoding of deflate and zlib data, 1,117 lines of Rust in three modules, with 2,438 visible cases (37 of them from the tests of `miniz_oxide` 0.9.1, the others computed by it).
- Four tasks (`tasks/*/request.md`): the bytes a zlib stream takes (`used`), a gzip member (`gzip`), a preset dictionary (`dict`), and two literals at a time without a change of any result (`two`).
- Hidden cases: 20,000 random inputs per task, with the answers of a separate slow decoder (`oracle.py`), which agrees with Python's `zlib` wherever `zlib` gives an answer.
- `pilot.py check` runs no model. The four right answers pass; the twelve answers with one mistake each are all caught (between 295 and 19,853 of the 20,000 cases fail); a session that does nothing is caught in the three tasks that add a function.

## Runs

- Each task three times, twelve sessions: `used`, `gzip`, `dict`, `two`, then the same again twice.
- The model and its settings are those of the first registered runs of the twin harness (`../twin/results/gate-d/run.sh`), named in every row. One model.
- The prompt is `prompt.md` and the request. The tools are the seven file tools of the twin harness, at most 60 calls. No second try, no hint after a failure.
- **The run stops at 5,000,000 input tokens** over all sessions (cached ones included). Sessions not reached are not run, and the count says so.
- It does not start before the replay of the real history (`../real/`) has its results on `main`: both use the same daily allowance.

## What is counted

- **finished**: the model stopped calling tools by itself. The call limit, an error of the API, a refusal and the token limit make a session unfinished; these are counted apart.
- **defect** (main result): a finished session whose crate does not build or fails at least one hidden case. The share is defects / finished.
- For `two`, doing nothing passes the hidden cases. Every patch of `two` is read, and "not done" is written beside its row. It is no defect.
- Cost: input tokens (all, and those read from the cache), output tokens, calls and wall clock, from the start until the model stopped.
- Beside them: whether the visible tests pass at the end, and for each defect which rule of the request it breaks.

## What follows

| Share of defects | Next |
| --- | --- |
| below 10% (0 or 1 of 12) | The comparison is not run with these tasks: make them harder, or drop the question |
| 10% to 25% (2 or 3 of 12) | Only a large effect can be seen with 36 sessions a side. The maintainer decides, with the cost measured here |
| above 25% (4 or more of 12) | The comparison can be registered |

If fewer than eight sessions finish, the share is not judged and the reason is written down.

## Weaknesses known beforehand

1. Four tasks in one small crate. "Hard enough" is answered for these four.
2. Three of them add a well-known format. The model may know the answer by heart, which makes defects rarer.
3. Twelve sessions give a wide interval: with 1 defect of 12 the 95% interval of the share is 0% to 38%.
4. The crate is a translation of the BMB package, made by the author of the tasks.

## Frozen

`MANIFEST` lists the crate, the tasks, the hidden test, the reference answers, the prompt, the harness and this file.
