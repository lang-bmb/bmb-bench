#!/usr/bin/env python3
"""The rows of gate D counted again in wall clock, model requests and money.

Gate D compared the arms in the tokens the API counted. This script reads the
same rows (the judged condition `port-rename-both`: three runs, two arms, 72
tasks) and prints, per task kind and overall, the ratio BMB / Rust of

  * the session's wall clock (`wall_s`),
  * the model requests (`model_usage.requests`),
  * weighted tokens, a stand-in for money: fresh input + 1.25 x input written
    to the cache + R x input read from the cache + 5 x output, with R = 0.1
    and R = 0.25 side by side. The weights have the shape of public price
    lists and are not a price; only their ratios matter here,
  * unweighted tokens (input + output), the figure gate D used.

A task's value in an arm is the median of its three runs. A ratio is given
twice: the ratio of the sums of the task values, and the median over the
tasks of the per-task ratio. The first table takes every task; the second
takes, per task and arm, only the runs that succeeded, and leaves out a task
with no successful run in either arm. The control condition (`port`, one run,
the 20 refactoring tasks) has its own table.

Every row must have `input_tokens >= cache_creation + cache_read` (the fresh
input is their difference); the script stops when one does not.

    cost.py            the tables, in Markdown
    cost.py --check    compare with cost.md beside this file

Standard library only. No model is called.
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = (1, 2, 3)
ARMS = ("bmb", "rust")
KIND = {
    "callers": "comprehension", "diag": "comprehension",
    "impact": "comprehension", "state": "comprehension",
    "rename": "rename", "swap": "swap", "replay": "replay",
    "history": "history",
}
KINDS = ("comprehension", "rename", "swap", "replay", "history")
MEASURES = (
    ("wall", "Wall clock (s)"),
    ("requests", "Requests"),
    ("w010", "Weighted tokens, cache read x 0.1"),
    ("w025", "Weighted tokens, cache read x 0.25"),
    ("plain", "Tokens, input + output (gate D)"),
)


def load(name):
    rows = []
    with open(os.path.join(HERE, name), encoding="utf-8") as h:
        for line in h:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def measures(row):
    u = row["model_usage"]
    made = u.get("cache_creation_input_tokens", 0)
    read = u.get("cache_read_input_tokens", 0)
    fresh = u["input_tokens"] - made - read
    if fresh < 0:
        sys.exit(f"{row['id']} ({row['arm']}): input_tokens does not hold the cache fields; not counted")
    base = fresh + 1.25 * made + 5 * u["output_tokens"]
    return {
        "wall": row["wall_s"],
        "requests": u["requests"],
        "w010": base + 0.1 * read,
        "w025": base + 0.25 * read,
        "plain": u["input_tokens"] + u["output_tokens"],
    }


def kind_of(task):
    return KIND[task.split("-")[1]]


def judged():
    """{arm: {task: [row of run 1, 2, 3]}}"""
    out = {a: {} for a in ARMS}
    for run in RUNS:
        for arm in ARMS:
            rows = load(f"sonnet-{run}-{arm}-port-rename-both.jsonl")
            ids = [r["id"] for r in rows]
            if len(rows) != 72 or len(set(ids)) != 72:
                sys.exit(f"run {run}, {arm}: expected 72 distinct tasks")
            for r in rows:
                out[arm].setdefault(r["id"], []).append(r)
    if set(out["bmb"]) != set(out["rust"]):
        sys.exit("the arms do not hold the same tasks")
    return out


def task_values(rows_by_task, only_success):
    """{task: {measure: median over the runs taken}}; a task with no run
    taken is absent."""
    out = {}
    for task, rows in rows_by_task.items():
        taken = [r for r in rows if r["success"]] if only_success else rows
        if not taken:
            continue
        ms = [measures(r) for r in taken]
        out[task] = {k: statistics.median(m[k] for m in ms) for k, _ in MEASURES}
    return out


def fmt(x, digits=0):
    return f"{x:,.{digits}f}"


def ratio_rows(values, tasks_of_kind):
    """Lines of the ratio table for the tasks both arms have a value for."""
    lines = []
    for key, title in MEASURES:
        lines.append(f"**{title}**")
        lines.append("")
        lines.append("| Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for kind in KINDS + ("all",):
            tasks = [t for t in tasks_of_kind(kind) if t in values["bmb"] and t in values["rust"]]
            if not tasks:
                lines.append(f"| {kind} | 0 | — | — | — | — |")
                continue
            b = sum(values["bmb"][t][key] for t in tasks)
            r = sum(values["rust"][t][key] for t in tasks)
            med = statistics.median(values["bmb"][t][key] / values["rust"][t][key] for t in tasks)
            lines.append(f"| {kind} | {len(tasks)} | {fmt(b)} | {fmt(r)} | {b / r:.2f} | {med:.2f} |")
        lines.append("")
    return lines


def session_rows(data):
    lines = ["| Kind | Sessions per arm | Tool calls, `bmb` | Tool calls, `rust` | Tool errors, `bmb` | Tool errors, `rust` | Sessions with an error, `bmb` | Sessions with an error, `rust` |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for kind in KINDS + ("all",):
        cells = {}
        for arm in ARMS:
            rows = [r for t, rs in data[arm].items() for r in rs if kind in ("all", kind_of(t))]
            cells[arm] = (len(rows),
                          statistics.median(r["tool_calls"] for r in rows),
                          statistics.median(r["tool_errors"] for r in rows),
                          sum(1 for r in rows if r["tool_errors"]))
        b, r = cells["bmb"], cells["rust"]
        lines.append(f"| {kind} | {b[0]} | {fmt(b[1], 1)} | {fmt(r[1], 1)} | {fmt(b[2], 1)} | {fmt(r[2], 1)} | {b[3]} | {r[3]} |")
    return lines


def control_rows():
    rows = {a: {r["id"]: measures(r) for r in load(f"sonnet-1-{a}-port.jsonl")} for a in ARMS}
    if set(rows["bmb"]) != set(rows["rust"]) or len(rows["bmb"]) != 20:
        sys.exit("control condition: expected the same 20 tasks in both arms")
    lines = ["| Measure | Kind | Tasks | `bmb` (sum) | `rust` (sum) | Ratio of sums | Median of task ratios |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for key, title in MEASURES:
        for kind in ("rename", "swap", "all"):
            tasks = [t for t in rows["bmb"] if kind in ("all", kind_of(t))]
            b = sum(rows["bmb"][t][key] for t in tasks)
            r = sum(rows["rust"][t][key] for t in tasks)
            med = statistics.median(rows["bmb"][t][key] / rows["rust"][t][key] for t in tasks)
            lines.append(f"| {title} | {kind} | {len(tasks)} | {fmt(b)} | {fmt(r)} | {b / r:.2f} | {med:.2f} |")
    return lines


def report():
    data = judged()
    all_tasks = sorted(data["bmb"])

    def tasks_of_kind(kind):
        return [t for t in all_tasks if kind in ("all", kind_of(t))]

    lines = ["# Gate D's rows in wall clock, requests and weighted tokens",
             "",
             "Printed by `cost.py` from the rows beside it; `cost.py --check` compares. The judged condition `port-rename-both`: three runs, two arms, 72 tasks. A task's value in an arm is the median of its three runs; sums are over those task values. The weighted tokens are fresh input + 1.25 x cache written + R x cache read + 5 x output; the weights are not a price.",
             "",
             "## Every task",
             ""]
    lines += ratio_rows({a: task_values(data[a], False) for a in ARMS}, tasks_of_kind)
    lines += ["## Successful runs only",
              "",
              "Per task and arm, the median over the runs that succeeded; a task is left out when either arm has no successful run.",
              ""]
    lines += ratio_rows({a: task_values(data[a], True) for a in ARMS}, tasks_of_kind)
    lines += ["## Per session: tool calls and tool errors (medians over the sessions, every run)", ""]
    lines += session_rows(data)
    lines += ["", "## The control condition (`port`, run 1, the 20 refactoring tasks, no rename tool)", ""]
    lines += control_rows()
    return "\n".join(lines) + "\n"


def main(argv):
    text = report()
    if argv[1:] == ["--check"]:
        with open(os.path.join(HERE, "cost.md"), encoding="utf-8") as h:
            if h.read() != text:
                sys.exit("cost.md is not what cost.py prints")
        return
    if argv[1:]:
        sys.exit(__doc__)
    sys.stdout.write(text)


if __name__ == "__main__":
    main(sys.argv)
