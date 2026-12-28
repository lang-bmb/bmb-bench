#!/usr/bin/env python3
"""Rust baseline for BMB.

Builds each benchmark three ways from the same algorithm:
  bmb     - `bmb build` (clang -O2); bounds checks removed only by proofs
  safe    - rustc -C opt-level=2, ordinary indexing (bounds-checked)
  unck    - rustc -C opt-level=2 --cfg unchecked (get_unchecked)
Outputs must agree before any timing is reported. Runs are interleaved
round-robin; the reported time is the median wall-clock of RUNS runs.

Usage: run.py [--runs N] [--out results/DATE.md] [--max-ratio R] [--max-instr-ratio R]

--max-ratio R exits 1 when some benchmark's BMB/safe-Rust ratio exceeds R
(the nightly performance check: G6 is +-5%, so R = 1.05;
being faster is not a regression). A benchmark above R is measured once more
with the same number of runs, and only one that is above R in both
measurements fails (on a shared CI runner one median of 15
runs crossed 1.05 on noise, gather 1.053 while the same day's quiet-machine
ratio was 0.979). A real regression shows in both; the report keeps the first
measurement and lists the second.

--max-instr-ratio R counts the instructions each program runs (callgrind, once
per program) and exits 1 when some benchmark's BMB/safe-Rust ratio of counts
exceeds R. The count does not depend on the machine's speed or load, so one
run decides: with the same compilers it is the same to within a few hundred
instructions of billions. This is the nightly limit (R = 1.02). The time limit
it replaced sat on kadane and gather, whose counts are equal to Rust's and
half of it. What a count does not see (cache misses, branch prediction) stays
in the reported times.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.append(os.path.join(ROOT, "bench"))
import lang_bmb  # noqa: E402
BENCHES = ["sieve", "isort", "kadane", "gcdsum", "hist", "gather", "vadd"]
VARIANTS = ["bmb", "safe", "unck"]
RUSTC = ["rustc", "-C", "opt-level=2", "-A", "warnings"]


def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def build(tmp):
    bmb = lang_bmb.path("target", "release", "bmb")
    sh(["cargo", "build", "--release", "--quiet"], cwd=lang_bmb.root())
    exes = {}
    for b in BENCHES:
        exes[(b, "bmb")] = os.path.join(tmp, f"{b}.bmb")
        sh([bmb, "build", os.path.join(HERE, f"{b}.bmb"), "-o", exes[(b, "bmb")]])
        exes[(b, "safe")] = os.path.join(tmp, f"{b}.safe")
        sh(RUSTC + ["-o", exes[(b, "safe")], os.path.join(HERE, f"{b}.rs")])
        exes[(b, "unck")] = os.path.join(tmp, f"{b}.unck")
        sh(RUSTC + ["--cfg", "unchecked", "-o", exes[(b, "unck")], os.path.join(HERE, f"{b}.rs")])
    return exes


def environment():
    cpu = ""
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "date": datetime.date.today().isoformat(),
        "cpu": cpu,
        "cores": os.cpu_count(),
        "os": platform.platform(),
        "rustc": sh(["rustc", "-V"]).strip(),
        "clang": sh(["clang", "--version"]).splitlines()[0],
    }


def measure(exes, benches, runs):
    """Wall-clock seconds per (bench, variant), runs interleaved round-robin."""
    times = {(b, v): [] for b in benches for v in VARIANTS}
    for _ in range(runs):
        for b in benches:
            for v in VARIANTS:
                t0 = time.perf_counter()
                subprocess.run([exes[(b, v)]], check=True, stdout=subprocess.DEVNULL)
                times[(b, v)].append(time.perf_counter() - t0)
    return times


def ratio(times, b):
    return round(statistics.median(times[(b, "bmb")]) / statistics.median(times[(b, "safe")]), 3)


def collected(text):
    """The instruction count in what callgrind writes to standard error."""
    m = re.search(r"Collected\s*:\s*(\d+)", text)
    if m is None:
        sys.exit("callgrind reported no count:\n" + text[-2000:])
    return int(m.group(1))


def instructions(exes, benches):
    """Instructions run per (bench, variant), BMB and safe Rust, several programs at a time."""
    def count(key):
        r = subprocess.run(["valgrind", "--tool=callgrind", "--callgrind-out-file=/dev/null", exes[key]],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        return collected(r.stderr)
    keys = [(b, v) for b in benches for v in ("bmb", "safe")]
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as ex:
        return dict(zip(keys, ex.map(count, keys)))


def heavier(counts, max_ratio):
    """(bench, ratio) of the benchmarks whose BMB/safe ratio of instruction counts exceeds max_ratio."""
    benches = dict.fromkeys(b for b, _ in counts)
    return [(b, round(counts[(b, "bmb")] / counts[(b, "safe")], 3))
            for b in benches if counts[(b, "bmb")] > max_ratio * counts[(b, "safe")]]


def confirmed(first, again, max_ratio):
    """Benchmarks above max_ratio in the first measurement and in the second.

    `again` holds the second measurement of the benchmarks that were above.
    Returns (bench, first ratio, second ratio) for those still above."""
    return [(b, first[b], again[b]) for b in first if first[b] > max_ratio and again[b] > max_ratio]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=9)
    ap.add_argument("--out")
    ap.add_argument("--max-ratio", type=float)
    ap.add_argument("--max-instr-ratio", type=float)
    args = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="bmb-bench-")
    try:
        exes = build(tmp)
        # Correctness first: every variant prints the same thing.
        outputs = {}
        for b in BENCHES:
            outs = {v: sh([exes[(b, v)]]) for v in VARIANTS}
            if len(set(outs.values())) != 1:
                sys.exit(f"{b}: outputs differ: {outs}")
            outputs[b] = outs["bmb"].split()
        times = measure(exes, BENCHES, args.runs)
        slow = []
        if args.max_ratio is not None:
            first = {b: ratio(times, b) for b in BENCHES}
            above = [b for b in BENCHES if first[b] > args.max_ratio]
            again = {b: ratio(measure(exes, above, args.runs), b) for b in above}
            slow = confirmed(first, again, args.max_ratio)
        counts = instructions(exes, BENCHES) if args.max_instr_ratio is not None else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    env = environment()
    rows = []
    for b in BENCHES:
        med = {v: statistics.median(times[(b, v)]) for v in VARIANTS}
        rows.append({
            "bench": b,
            "output": outputs[b],
            "ms": {v: round(med[v] * 1000, 1) for v in VARIANTS},
            "bmb_vs_safe": round(med["bmb"] / med["safe"], 3),
            "bmb_vs_unck": round(med["bmb"] / med["unck"], 3),
        })
        if counts is not None:
            rows[-1]["instructions"] = {v: counts[(b, v)] for v in ("bmb", "safe")}
    lines = [
        f"# Rust baseline ({env['date']})",
        "",
        f"- Environment: {env['cpu']} ({env['cores']} cores), {env['os']}",
        f"- Tools: {env['rustc']}; {env['clang']}; bmb `build` (clang -O2)",
        f"- Method: the median (wall clock) of {args.runs} interleaved runs per variant. Measured after the outputs were checked to agree.",
        "- A ratio < 1 means BMB is faster.",
        "",
        "| Bench | BMB ms | Rust safe ms | Rust unchecked ms | BMB/safe | BMB/unchecked |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        m = r["ms"]
        lines.append(
            f"| {r['bench']} | {m['bmb']} | {m['safe']} | {m['unck']} | {r['bmb_vs_safe']} | {r['bmb_vs_unck']} |"
        )
    if args.max_ratio is not None:
        above = [b for b in BENCHES if rows[BENCHES.index(b)]["bmb_vs_safe"] > args.max_ratio]
        if above:
            lines += ["", f"- Measured again (BMB/safe > {args.max_ratio}, the same {args.runs} runs): " + ", ".join(
                f"{b} {again[b]}" for b in above) + ". Only what is above the limit in both measurements counts as a failure."]
    if counts is not None:
        lines += ["", f"Instructions run (callgrind). The limit is a BMB/safe ratio of {args.max_instr_ratio}.", "",
                  "| Bench | BMB | Rust safe | BMB/safe |", "| --- | ---: | ---: | ---: |"]
        lines += [f"| {b} | {counts[(b, 'bmb')]:,} | {counts[(b, 'safe')]:,} | {counts[(b, 'bmb')] / counts[(b, 'safe')]:.3f} |"
                  for b in BENCHES]
    report = "\n".join(lines) + "\n"
    print(report)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as f:
            f.write(report)
        with open(os.path.splitext(args.out)[0] + ".jsonl", "w") as f:
            f.write(json.dumps({"env": env, "runs": args.runs}, ensure_ascii=False) + "\n")
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if slow:
        sys.exit(f"BMB/safe Rust above {args.max_ratio} in both measurements: "
                 + ", ".join(f"{b} {a} then {c}" for b, a, c in slow))
    if counts is not None and heavier(counts, args.max_instr_ratio):
        sys.exit(f"BMB/safe Rust instructions above {args.max_instr_ratio}: "
                 + ", ".join(f"{b} {r}" for b, r in heavier(counts, args.max_instr_ratio)))


if __name__ == "__main__":
    main()
