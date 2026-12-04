# INTENT, third freeze (H-INTENT, ADR-0078)

The item set of [`bench/intent`](../intent/README.md) made again with the compiler at `lang-bmb` `352de09d`. What the set is, how it is built, the arms, the criterion and the limits are in that README; this file says only what differs.

**Why a third freeze.** The examples of an item are the solver's answers under a fixed seed and resource limit, so they are the same bytes run after run on one compiler, and the gate makes them again with the current compiler and compares. Between the second freeze (`8ba498b0`) and `352de09d` the compiler's encoding changed: of the 90 items, 42 no longer had the committed text. In 35 only the `rlimit` of the summary row differed (what the solver spent), and in 7 an example differed. No model has been run on the set, so it is made again and frozen again, as the README of the second freeze says. A frozen file is never edited in this repository, so the new freeze is this directory and `bench/intent/changes` stays as it was.

| File | Contents |
| --- | --- |
| `changes/*.json` | the 90 items (frozen). 48 are byte for byte those of the second freeze |
| `set.json` | as in `bench/intent`, with `generated_with` `352de09d` and the generator named as `../intent/gen.py` (frozen) |
| `prompt.md` | the reviewer's system prompt, the same bytes as `bench/intent/prompt.md` (frozen) |
| `MANIFEST` | SHA-256 of the above, of the generator and of the files of `bench/review` and `bench/bvb` the set rests on |

The generator and the tests are those of `bench/intent` (`gen.py`, `test_intent.py`); the tests read this directory.

```sh
python3 bench/review/harness.py --set bench/intent-3 view --arm spec+examples --change vb-mbpp-62-smallest.weak
python3 bench/intent/test_intent.py        # the gate job; needs `bmb`
```

**What the gate compares.** Everything of an item's examples but the `rlimit` of the summary row. That number moves with any change of the encoding and tells the reviewer nothing; it stays in the text the reviewer is shown, because the text is the tool's output as printed. An example that changes still fails the gate, and the set is then frozen again or, once a model has been run on it, the comparison is taken out of the gate and run only with the compiler of `generated_with`.

**What changed in the numbers of the README of `bench/intent`.** The counts about the examples (rows per kind, items with two `allowed` results for one input, the 84 of 90 the one-signal rule gets right, the mean rows 7.93 and 9.93) are the same. The mean view tokens are the same to one decimal (216.1 for `code+spec`, 359.0 for `spec+examples`). The ratio of the two is 1.661 (1.662 in the second freeze; 1.544 for `clean`, 1.785 for `defect`, as before), 1.486 with the intent. No item is within the criterion of 1/2, as before.
