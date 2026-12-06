#!/usr/bin/env python3
"""Judged rows whose wording no statement shows.

For each history of gate-d-h2 and each replay of gate-d: the diagnostic rows
of the task's codes in the expected output of what the task is judged on (a
step's own cases, and the fixture's corpus, which the last step runs), and
whether the statement of the code's step shows a row of that shape
(`port_replay.shape`: the message and the fix's message without what stands
between backticks and without numbers).

    unshown.py           a line per task, then its rows of a shape not shown

The expected outputs are those `pair.py` keeps per commit (`$PAIR_CACHE`,
default `~/.cache/bmb/twin`); a `pair.py check` of the two sets writes them.
Standard library only.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TWIN = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, TWIN)
import port_replay  # noqa: E402


def rows(expected, name):
    """The diagnostic rows in the expected output of a case; None when the
    output is not kept."""
    try:
        with open(os.path.join(expected, name + ".out"), encoding="utf-8", errors="replace") as h:
            text = h.read()
    except FileNotFoundError:
        return None
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{") and '"code"' in line:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return [r for r in out if "message" in r]


def shown(prompt):
    """The shapes of the example rows of a statement."""
    return {port_replay.shape(r) for r in rows_of_text(prompt)}


def rows_of_text(text):
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{") and '"code"' in line:
            yield json.loads(line)


def main():
    with open(os.path.join(TWIN, "fixtures", "port-full", "fixture.json"), encoding="utf-8") as h:
        fixture = json.load(h)
    base = os.environ.get("PAIR_CACHE", os.path.join(os.path.expanduser("~"), ".cache", "bmb", "twin"))
    expected = os.path.join(base, fixture["commit"], "expected")
    corpus = [c["name"] for c in fixture["corpus"]]
    for d, pattern in (("gate-d-h2", "h*.json"), ("gate-d", "t*.json")):
        for f in sorted(glob.glob(os.path.join(TWIN, d, pattern))):
            with open(f, encoding="utf-8") as h:
                task = json.load(h)
            found = set()
            for i, step in enumerate(task.get("steps") or [task]):
                code = re.search(r"diagnostic (\w+)", step["prompt"]).group(1)
                shapes = shown(step["prompt"])
                for where, names in (("step", [c["name"] for c in step.get("cases", [])]), ("corpus", corpus)):
                    for name in names:
                        rs = rows(expected, name)
                        if rs is None:
                            raise SystemExit(f"no expected output of {name} under {expected}: run pair.py check first")
                        for r in rs:
                            if r["code"] == code and port_replay.shape(r) not in shapes:
                                found.add((i + 1, code, where, name, r["message"]))
            print(f"{d}/{task['id']}: {len(found)} rows of a shape the statement does not show, "
                  f"in {len({(w, n) for _, _, w, n, _ in found})} cases")
            for row in sorted(found):
                print("   step %d %s %s %s: %s" % row)


if __name__ == "__main__":
    main()
