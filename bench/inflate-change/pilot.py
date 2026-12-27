#!/usr/bin/env python3
"""How often does a model leave a defect in a change of `inflate`? The Rust side only: a pilot.

    pilot.py check                          no model: the right answers pass and every wrong one is caught
    pilot.py run --agent KIND --out F.jsonl the pilot: each of the four tasks three times
    pilot.py show F.jsonl                   the table of the rows

`crate/` decodes deflate and zlib data. A session gets it, the request of one task (`tasks/*/request.md`) and the
file tools of the port-twin harness (`../twin/pair.py`: list_dir, read_file, grep, write_file, edit_file, cargo_build,
cargo_test), and ends when the model stops calling tools. Then the crate is judged on 20,000 random inputs that the
model does not see (`oracle.py` says what is right). A row has the outcome, the calls, the tokens and the time.

A session is `finished` when the model stopped by itself. A finished session has a `defect` when the crate does not
build or a hidden case fails. An unfinished one (the call limit, an error of the API, the token limit) is counted apart.
The run stops at INPUT_LIMIT input tokens over all rows of the output file; it goes on where it stopped.

REGISTRATION.md says what is measured. Python 3 standard library only.
"""
import argparse
import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "twin"))
sys.path.insert(0, str(HERE.parent / "m1"))
sys.path.insert(0, str(HERE))
import oracle  # noqa: E402
import pair  # noqa: E402

TASKS = ["used", "gzip", "dict", "two"]
TIMES = 3
INPUT_LIMIT = 5_000_000
COUNT, SEED = 20000, "hidden 1"
NEW = {
    "used": 'match lib::decompress_to_vec_zlib_used(inp, max) { Ok((v, n)) => format!("{} {n}", bytes("ok", &v)), '
            'Err(e) => format!("{} 0", failed(e)) }',
    "gzip": "show(lib::decompress_to_vec_gzip_with_limit(inp, max))",
    "dict": "show(lib::decompress_to_vec_zlib_with_dict(inp, dict, max))",
    "two": '"-".to_string()',
}
# The right answer with one mistake each: (name, what to replace, with what)
WRONG = {
    "used": [
        ("without the checksum", "Ok(j + 4)", "Ok(j)"),
        ("the whole input", "Ok(j + 4)", "Ok(inp.len())"),
    ],
    "gzip": [
        ("header checksum not looked at", "crc32(&inp[..i]) & 65535", "inp[i] as u32 + inp[i + 1] as u32 * 256"),
        ("length not looked at", " && little(inp, j + 4) == out.len() as u32", ""),
        ("reserved flags allowed", " || flags & 224 != 0", ""),
        ("extra field one byte short", "i = i + 2 + n;", "i = i + 1 + n;"),
    ],
    "dict": [
        ("limit counts the dictionary", "max.saturating_add(dict.len())", "max.max(dict.len())"),
        ("checksum over the dictionary too", "as usize, out.as_slice())\n}\n\n/// Decodes a",
         "as usize, all.as_slice())\n}\n\n/// Decodes a"),
        ("window size not checked", " || inp[0] >> 4 > 7", ""),
    ],
    "two": [
        ("second code may not fit", "g >> 9 <= b.count && ", ""),
        ("second literal past the limit", " && out.len() < max", ""),
        ("second code may be no literal", " && g & 256 == 0", ""),
    ],
}


def sources(crate):
    return {p.relative_to(crate).as_posix(): p.read_text(encoding="utf-8") for p in sorted((crate / "src").rglob("*.rs"))}


def wanted(task, work):
    """The hidden cases and the right lines, made once in a work directory."""
    c, w = work / f"{task}.cases", work / f"{task}.lines"
    if not w.exists():
        cs = list(oracle.cases(task, COUNT, SEED))
        c.write_bytes(oracle.packed(cs))
        w.write_text("".join(oracle.expected(task, n, d, x) + "\n" for n, d, x in cs))
    return c, w.read_text().splitlines()


def judge(task, crate, work):
    """The crate as the session left it: does it build, do the visible tests pass, how many hidden cases fail."""
    copy, target = work / "judged", work / "judge-target"
    # Built from nothing: cargo goes by the times of the files, and the copy of an older crate would be judged by the
    # program of the crate before it.
    for d in (copy, target):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(crate, copy, ignore=shutil.ignore_patterns("target"))
    # The visible tests are the ones the crate came with: a session may have changed them.
    for f in (HERE / "crate" / "tests").iterdir():
        shutil.copy(f, copy / "tests" / f.name)
    shutil.copy(HERE / "crate" / "Cargo.toml", copy / "Cargo.toml")
    code, out = pair.cargo(copy, str(target), ["test", "--test", "cases"])
    row = {"visible": code == 0}
    (copy / "src" / "bin").mkdir(exist_ok=True)
    (copy / "src" / "bin" / "hidden.rs").write_text((HERE / "hidden.rs").read_text().replace("//NEW", NEW[task]))
    # Overflow is checked, as it is in the tests a session runs.
    code, out = pair.cargo(copy, str(target),
                           ["build", "--release", "--config", "profile.release.overflow-checks=true", "--bin", "hidden"])
    if code != 0:
        return {**row, "builds": False, "hidden_failed": None, "first": out[-600:]}
    cases, right = wanted(task, work)
    with cases.open("rb") as f:
        try:
            done = subprocess.run([target / "release" / "hidden"], stdin=f, capture_output=True, text=True,
                                  timeout=600)
            got, said = done.stdout.splitlines(), done.stderr[-200:]
        except subprocess.TimeoutExpired:
            got, said = [], "timed out"
    bad = [i for i, r in enumerate(right) if i >= len(got) or got[i] != r]
    row.update(builds=True, hidden_failed=len(bad))
    if bad:
        row["first"] = f"case {bad[0]}: expected {right[bad[0]]}; got {got[bad[0]] if bad[0] < len(got) else said}"
    return row


class Limited:
    """An agent that is stopped once the run has read `left` more input tokens."""

    def __init__(self, agent, left):
        self.agent, self.left, self.over = agent, left, False

    def __getattr__(self, name):
        return getattr(self.agent, name)

    @property
    def stop(self):
        return "token_limit" if self.over else getattr(self.agent, "stop", None)

    def next_calls(self, last):
        if read_tokens(self.agent.usage) >= self.left:
            self.over = True
            return []
        return self.agent.next_calls(last)


def read_tokens(usage):
    """Input tokens, those read from the API's cache or written to it included (both agents count so)."""
    return usage["input_tokens"]


def session(task, agent, work, left=INPUT_LIMIT):
    """One session and its judgement: a row and the patch it left."""
    crate = work / "code"
    for d in (crate, work / "target"):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(HERE / "crate", crate, ignore=shutil.ignore_patterns("target"))
    before = sources(crate)
    tools = pair.RustTools(str(crate), str(work / "target"))
    try:
        m, _ = pair.drive(Limited(agent, left), tools, False)
    finally:
        tools.close()
    after = sources(crate)
    patch = "".join(
        line for name in sorted({*before, *after}) if before.get(name) != after.get(name)
        for line in difflib.unified_diff(before.get(name, "").splitlines(True), after.get(name, "").splitlines(True),
                                         f"a/{name}", f"b/{name}"))
    finished = not m["limit_hit"] and m["stop"] not in ("api_error", "token_limit", "length", "max_tokens", "refusal")
    row = {"task": task, "finished": finished, "changed": bool(patch), **judge(task, crate, work), **m}
    row["defect"] = bool(not row["builds"] or row["hidden_failed"])
    return row, patch


def answer_calls(task, work, wrong=None):
    """The right answer (or it with one mistake) as the calls of a session."""
    tree = work / "answer"
    shutil.rmtree(tree, ignore_errors=True)
    shutil.copytree(HERE / "crate", tree)
    before = sources(tree)
    done = subprocess.run(["patch", "-p1", "-s", "--no-backup-if-mismatch"], cwd=tree, capture_output=True, text=True,
                          input=(HERE / "tasks" / task / "answer.patch").read_text())
    if done.returncode:
        sys.exit(f"{task}: {done.stdout}{done.stderr}")
    unit = tree / "src" / "inflate.rs"
    if wrong:
        text = unit.read_text()
        if wrong[1] not in text:
            sys.exit(f"{task}: {wrong[0]}: not found: {wrong[1]}")
        unit.write_text(text.replace(wrong[1], wrong[2], 1))
    return [["write_file", {"path": n, "content": t}] for n, t in sources(tree).items() if before.get(n) != t]


def check(work):
    """No model. The answers go through the tools as a session's calls do."""
    failed = 0
    print("| Task | Answer | Finished | Changed | Visible tests | Hidden cases failed |\n| --- | --- | --- | --- | --- | ---: |")
    for task in TASKS:
        rows = [("right", None, False), ("nothing done", (), task != "two")] + [(w[0], w, True) for w in WRONG[task]]
        for name, wrong, defect in rows:
            calls = [] if wrong == () else answer_calls(task, work, wrong)
            row, patch = session(task, pair.Scripted(calls), work)
            ok = row["finished"] and row["defect"] == defect and row["changed"] == bool(patch) == bool(calls)
            ok = ok and (name != "right" or row["visible"])
            failed += not ok
            n = "does not build" if not row["builds"] else row["hidden_failed"]
            print(f"| {task} | {name} | {row['finished']} | {row['changed']} | {row['visible']} | {n}{'' if ok else ' **WRONG**'} |", flush=True)
            if not ok:
                print(row.get("first"), file=sys.stderr)
    # The limits are met.
    class Talker(pair.Scripted):
        def next_calls(self, last):
            self.usage["input_tokens"] += 10
            return [("list_dir", {})]
    for left, stop in ((25, "token_limit"), (INPUT_LIMIT, None)):
        m, _ = pair.drive(Limited(Talker([]), left), pair.RustTools(str(HERE / "crate"), str(work / "target")), False)
        ok = m["stop"] == stop and m["limit_hit"] == (stop is None)
        failed += not ok
        print(f"limit of {left} input tokens: {m['tool_calls']} calls, stop {m['stop']}{'' if ok else ' **WRONG**'}")
    return failed


def run(kind, out, sessions, work):
    from model_api import make_model_agent
    rows = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    done = {(r["task"], r["time"]) for r in rows}
    system = (HERE / "prompt.md").read_text()
    for time in range(1, TIMES + 1):
        for task in TASKS:
            if (task, time) in done:
                continue
            left = INPUT_LIMIT - sum(read_tokens(r["model_usage"]) for r in rows)
            if left <= 0:
                print(f"stopped: {INPUT_LIMIT} input tokens are used", file=sys.stderr)
                return 3
            agent = make_model_agent(kind, system, (HERE / "tasks" / task / "request.md").read_text())
            if agent is None:
                sys.exit(f"unknown agent {kind}")
            row, patch = session(task, agent, work, left)
            row = {"task": task, "time": time, "agent": kind, "settings": getattr(agent, "settings", None), **row, "patch": patch}
            sessions.mkdir(parents=True, exist_ok=True)
            (sessions / f"{task}-{time}.json").write_text(json.dumps(getattr(agent, "requests", []), ensure_ascii=False))
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows.append(row)
            print(task, time, "finished" if row["finished"] else row["stop"], "defect" if row["defect"] else "right", flush=True)
    show(out)
    return 0


def show(file):
    rows = [json.loads(x) for x in file.read_text().splitlines()]
    print("| Task | Time | Finished | Changed | Hidden cases failed | Calls | Input tokens | Output tokens | Seconds |")
    print("| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for r in rows:
        u = r["model_usage"]
        n = "does not build" if not r["builds"] else r["hidden_failed"]
        print(f"| {r['task']} | {r['time']} | {r['finished'] or r['stop'] or 'call limit'} | {r['changed']} | {n} | {r['tool_calls']} "
              f"| {read_tokens(u)} | {u.get('output_tokens', 0)} | {r['wall_s']:.0f} |")
    ended = [r for r in rows if r["finished"]]
    print(f"\nFinished {len(ended)} of {len(rows)}; with a defect {sum(r['defect'] for r in ended)} of {len(ended)}.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["check", "run", "show"])
    ap.add_argument("file", nargs="?", type=Path)
    ap.add_argument("--agent")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--work", type=Path, help="keep the work directory here")
    a = ap.parse_args()
    if a.what == "show":
        return show(a.file)
    work = a.work or Path(tempfile.mkdtemp(prefix="inflate-change-"))
    work.mkdir(parents=True, exist_ok=True)
    try:
        if a.what == "check":
            return 1 if check(work.resolve()) else 0
        if not a.agent or not a.out:
            ap.error("run needs --agent and --out")
        return run(a.agent, a.out, a.out.with_suffix(".sessions"), work.resolve())
    finally:
        if not a.work:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
