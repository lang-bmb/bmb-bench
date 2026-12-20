#!/usr/bin/env python3
"""Real-history replay: the two measurements of BCB and of the trunk replay
on the git history of lang-bmb itself. The registered run is described in
REGISTRATION.md; MANIFEST freezes the files it reads.

The history is real: the first-parent commits of lang-bmb in a range given
by two hashes. `selfhost/` (BMB) is a port of `compiler/` (Rust); a commit
that changes both is a twin. Nothing is generated: every tree that an arm
checks is a tree of that history (`stale` also builds cherry-picks of its
commits onto older trees of it, and says so).

    real.py survey --out H.jsonl [--first HASH] [--last HASH]
            the frozen input: one row per commit of the range that changes an
            input of either side (which side, files, lines)
    real.py defs H.jsonl --work W --out D.jsonl
            per BMB commit: whether the fixed compiler accepts the tree
            (`bmb check`), and the definition-level diff to the commit before
            (`bmb reads`): definitions added, removed, changed, and those
            whose proof key changed; per Rust commit the functions changed
            (`bench/twin/index.py`) and the names both sides changed
    real.py stale H.jsonl D.jsonl --work W --out S.jsonl [--windows 1,2,4,8]
            how much staleness the history admits (no proof, no timing): does
            commit k cherry-pick onto the tree W commits earlier, does the
            result check, and did the commits in between write a definition
            it writes
    real.py run H.jsonl --work W --out R.jsonl --arms b1,rust [--from K] [--upto K]
            [--b0-at K,K..|types:D.jsonl] [--noop] [--gate build|verify] [--allow-load]
            (arms: b1, b0, bd, rust)
            the cumulative-cost replay; the same command continues a stopped run.
            A file W/STOP stops it between two rows (exit code 75); a row cut
            off by a kill is recorded as a `cut` row when the run continues
            (bench/real/carry.py starts, stops and continues a run)
    real.py table R.jsonl.. [--defs D.jsonl] [--complete K]
            cumulative CPU and wall per arm and subset, the draft verdict lines

Arms (bench/real/REGISTRATION.md says why these):

  b1    BMB, kept cache. At every commit that changes `selfhost/*.bmb`:
        `bmb build --cache C --stats S selfhost/*.bmb -o EXE` (the proof gate
        and the build in one command, as arm B1 of BCB). A commit that does
        not change those files costs nothing (its inputs are byte-identical
        to the last tree checked).
  b0    the same command with an empty cache, at the commits `--b0-at` names.
  bd    BMB's output oracle: the port's differential tests. At every commit
        that changes `selfhost/*.bmb`, in a checkout of that commit with its
        `target/` kept from the commit before: `cargo build` (that commit's
        own Rust compiler, the reference the cases compare with), then that
        commit's `scripts/difftest.py run tests/port/cases.json`. The two are
        timed apart. The account Bd is the second command alone: the
        reference build is a cost of having a Rust compiler, which the rust
        arm pays. Bd includes what the commit's script builds for its cases
        with the commit's compiler (the port among them, proved again by a
        compiler that is not the fixed one), so it charges BMB more than the
        cases' runs; it is not reduced. A commit before the tests existed
        has a row with `absent` and no cost.
  rust  Rust. At every commit that changes an input of the crate or of its
        tests (RUST_INPUTS): `cargo build`, `cargo test --no-run`,
        `cargo test`, each timed, in a checkout of that commit with a kept
        target directory. One replay serves three accounts: R1 (all three
        commands: every test of the crate whenever an input changed, which
        is the selection cargo's own granularity gives), Rbt (the two builds,
        no test run) and Rb (`cargo build` alone). Rb and Rbt are floors: no
        selection of tests can cost less than building.

Cost is CPU seconds (user + sys of the command and everything it waited
for, `wait4`, as in BCB) and wall seconds. The compiler is copied to
W/bin/bmb at the first run and every run uses that copy. A run refuses to
start when the machine is loaded (1-minute load average above LOAD_MAX),
and writes the load average into every row.

Uses $BMB or $LANG_BMB/target/release/bmb, git, cargo; $LANG_BMB names the
lang-bmb checkout (its history is read; its working tree is not touched:
the harness works in clones under W).
"""

import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "bench"))
sys.path.insert(0, os.path.join(ROOT, "bench", "twin"))
import lang_bmb  # noqa: E402
import index  # noqa: E402  (bench/twin: the function-level cut of Rust files)

# The first and the last commit of the registered range (REGISTRATION.md,
# section 3): the commit that started the port, and the last first-parent
# commit of lang-bmb's main dated before 2026-12-18 00:00 UTC. The pilot's
# range ended at b09093b0 (results/pilot-1/).
FIRST = "df5b9abb"
LAST = "80f9c705"

# What each side's check reads. A commit is a row of the history when it
# changes a path of either list.
BMB_INPUTS = ["selfhost"]
RUST_INPUTS = ["compiler", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "scripts/toolchain.env",
               "lib/std", "tests"]
# The part of RUST_INPUTS that is the crate itself (the rest is data its
# build script embeds and files its tests read).
RUST_CRATE = ["compiler", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml"]
RUST_SRC = ["compiler/src"]

LOAD_MAX = 0.7
QUIET_WAIT = 900    # seconds a run waits for the load to fall below LOAD_MAX

# The registered run: MANIFEST names, one per line, the SHA-256 of each file
# the run reads (paths from this directory) and of the fixed compiler (the
# name `bmb`, the copy in W/bin). A run of the history in this directory is
# registered only when every hash holds, and refused when one does not.
MANIFEST = os.path.join(HERE, "MANIFEST")
HISTORY = os.path.join(HERE, "history.jsonl")
BAND = (0.9, 1.1)   # BCB's host variation (bench/bcb/results/inf19/)


# ------------------------------------------------------------------ helpers

def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"real: git {' '.join(args[:3])} .. failed\n{r.stderr[-2000:]}")
    return r.stdout


def measure(cmd, cwd=None, env=None):
    """Runs cmd; (cpu seconds, wall seconds, stdout, stderr, exit code). The
    CPU is the child's with everything it waited for (`wait4`), as in
    bench/bcb/bcb.py; here a failing command is a result, not an error."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = time.monotonic()
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=err, stdin=subprocess.DEVNULL)
        _, status, usage = os.wait4(p.pid, 0)
        code = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - start
        out.seek(0)
        err.seek(0)
        data, errs = out.read().decode(errors="replace"), err.read().decode(errors="replace")
    return usage.ru_utime + usage.ru_stime, wall, data, errs, code


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def load(path):
    """(header, rows) of a JSONL file; a line cut off by a kill, and what
    follows it, is dropped. Later header lines (continuations) are kept in
    header["continued"]."""
    head, rows = None, []
    if not os.path.exists(path):
        return None, []
    for line in open(path, encoding="utf-8").read().splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            break
        if r.get("header"):
            if head is None:
                head = dict(r, continued=[])
            else:
                head["continued"].append(r)
        else:
            rows.append(r)
    return head, rows


def rewrite_whole_lines(path):
    """Drops a cut last line in place, so a continuation appends to whole lines."""
    if not os.path.exists(path):
        return
    good = []
    for line in open(path, encoding="utf-8").read().splitlines():
        try:
            json.loads(line)
        except ValueError:
            break
        good.append(line)
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(x + "\n" for x in good))


def bmb_binary():
    b = os.environ.get("BMB")
    if b:
        return b
    return lang_bmb.path("target", "release", "bmb")


def registered(history, bmb):
    """Whether a run of `history` with the compiler `bmb` is the registered
    run. Another history (a test's, a slice made by hand) is never
    registered; the frozen one with any hash that does not hold is refused."""
    if not os.path.exists(MANIFEST) or os.path.realpath(history) != os.path.realpath(HISTORY):
        return False
    bad = []
    for line in open(MANIFEST, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        want, name = line.split(None, 1)
        p = bmb if name == "bmb" else os.path.join(HERE, name)
        if not os.path.exists(p) or sha(p) != want:
            bad.append(name)
    if bad:
        sys.exit(f"real: {', '.join(bad)} differ from {MANIFEST}; the registered run reads the frozen files only")
    return True


def pin(work):
    """W/bin/bmb: the one compiler of every run in W, with the commit of the
    checkout it was copied from beside it."""
    p = os.path.join(work, "bin", "bmb")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copy2(bmb_binary(), p)
        with open(p + ".commit", "w", encoding="utf-8") as f:
            f.write((lang_bmb.commit() or "unknown") + "\n")
    return p


def clone(work, name):
    """A clone of the lang-bmb checkout under W (the arms check commits out
    there; the checkout LANG_BMB names is only read)."""
    d = os.path.join(work, name)
    if not os.path.isdir(os.path.join(d, ".git")):
        os.makedirs(work, exist_ok=True)
        r = subprocess.run(["git", "clone", "-q", "--no-checkout", lang_bmb.root(), d], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"real: git clone failed\n{r.stderr}")
    return d


def checkout(repo, commit):
    """The tree of `commit`, with nothing else in it. Only files that differ
    are rewritten, so a kept cargo target directory sees what changed."""
    git(repo, "checkout", "-q", "--detach", "--force", commit)
    git(repo, "clean", "-q", "-fdx")


def machine(work):
    def out(cmd, cwd=ROOT):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd).stdout.strip()
        except OSError:
            return None
    model = None
    try:
        model = next(x.split(":", 1)[1].strip() for x in open("/proc/cpuinfo") if x.startswith("model name"))
    except (OSError, StopIteration):
        pass
    b = os.path.join(work, "bin", "bmb")
    cf = b + ".commit"
    frozen = os.path.exists(os.path.join(HERE, "MANIFEST"))
    return {"cpus": os.cpu_count(), "cpu": model, "load": os.getloadavg()[0],
            "rustc": out(["rustc", "-V"]), "cargo": out(["cargo", "-V"]), "z3": out(["z3", "--version"]),
            "commit": out(["git", "rev-parse", "HEAD"]),
            "dirty": bool(out(["git", "status", "--porcelain", "--untracked-files=no"])),
            "harness": "frozen" if frozen else "not frozen (draft)",
            "bmb_sha": sha(b) if os.path.exists(b) else None,
            "bmb_commit": open(cf, encoding="utf-8").read().strip() if os.path.exists(cf) else None}


# ------------------------------------------------------------------- survey

def changed_paths(repo, commit, paths):
    return [x for x in git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-m", "--first-parent",
                           commit, "--", *paths).splitlines() if x]


def numstat(repo, commit, paths):
    add = rem = 0
    for line in git(repo, "diff-tree", "--no-commit-id", "--numstat", "-r", "-m", "--first-parent",
                    commit, "--", *paths).splitlines():
        a, d, _ = line.split("\t", 2)
        if a != "-":
            add, rem = add + int(a), rem + int(d)
    return [add, rem]


def survey_rows(repo, first, last):
    """The header and the rows of the history `first^..last` (first-parent)."""
    first_full = git(repo, "rev-parse", first + "^{commit}").strip()
    last_full = git(repo, "rev-parse", last + "^{commit}").strip()
    chain = git(repo, "rev-list", "--first-parent", "--reverse", f"{first_full}^..{last_full}").split()
    rows = []
    for c in chain:
        b = [x for x in changed_paths(repo, c, BMB_INPUTS) if x.endswith(".bmb")]
        r = changed_paths(repo, c, RUST_INPUTS)
        if not b and not r:
            continue
        src = [x for x in r if x.startswith("compiler/src/")]
        crate = [x for x in r if any(x == p or x.startswith(p + "/") for p in RUST_CRATE)]
        rows.append({"k": len(rows), "commit": c,
                     "date": git(repo, "show", "-s", "--format=%cs", c).strip(),
                     "bmb": bool(b), "rust": bool(r), "rust_crate": bool(crate), "rust_src": bool(src),
                     "bmb_files": len(b), "bmb_lines": numstat(repo, c, BMB_INPUTS),
                     "rust_src_files": len(src), "rust_src_lines": numstat(repo, c, RUST_SRC),
                     "rust_other_files": len(r) - len(src)})
    head = {"header": True, "repository": "https://github.com/lang-bmb/lang-bmb", "first": first_full,
            "last": last_full, "walk": "first-parent", "range_commits": len(chain), "rows": len(rows),
            "bmb_inputs": BMB_INPUTS, "rust_inputs": RUST_INPUTS, "rust_crate": RUST_CRATE}
    return head, rows


def survey_text(repo, first, last):
    head, rows = survey_rows(repo, first, last)
    return "".join(json.dumps(x) + "\n" for x in [head] + rows)


def survey(args):
    text = survey_text(lang_bmb.root(), args.first, args.last)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    head, rows = load(args.out)
    n = lambda p: sum(1 for r in rows if p(r))  # noqa: E731
    print(f"range {head['first'][:8]}^..{head['last'][:8]}: {head['range_commits']} first-parent commits, "
          f"{len(rows)} change an input of a side")
    print(f"  change selfhost/*.bmb: {n(lambda r: r['bmb'])}")
    print(f"  change an input of the Rust side: {n(lambda r: r['rust'])} "
          f"(the crate: {n(lambda r: r['rust_crate'])}; compiler/src: {n(lambda r: r['rust_src'])})")
    print(f"  twins (selfhost and compiler/src): {n(lambda r: r['bmb'] and r['rust_src'])}; "
          f"selfhost and any Rust input: {n(lambda r: r['bmb'] and r['rust'])}; "
          f"selfhost only: {n(lambda r: r['bmb'] and not r['rust'])}; Rust only: {n(lambda r: r['rust'] and not r['bmb'])}")


# --------------------------------------------------------- definition diffs

def reads(bmb, repo):
    """`bmb reads` of the port's files in `repo`: ({definition: row},
    {type: digest}), or None when the program does not check. The standard
    library's definitions (embedded in the compiler, so the same at every
    commit) are left out."""
    files = sorted(glob.glob(os.path.join(repo, "selfhost", "*.bmb")))
    r = subprocess.run([bmb, "reads", *[os.path.relpath(f, repo) for f in files]], cwd=repo,
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return parse_reads(r.stdout)


def parse_reads(text):
    defs, types = {}, {}
    for line in text.splitlines():
        if not line.startswith("{"):
            continue
        row = json.loads(line)
        if "def" in row and not row["def"].startswith("std::"):
            own = next((x["digest"] for x in row["reads"] if x["kind"] == "self"), None)
            defs[row["def"]] = {"kind": row["kind"], "key": row["key"], "self": own, "contract": row.get("contract"),
                                "rows": len(row["reads"])}
        elif "type" in row and not row["type"].startswith("std::"):
            types[row["type"]] = row["digest"]
    return defs, types


def def_diff(old, new):
    """What a commit did at definition level, from two `reads` results
    ((defs, types) each; `old` may be ({}, {}))."""
    od, ot = old
    nd, nt = new
    both = [d for d in nd if d in od]
    changed = sorted(d for d in both if nd[d]["self"] != od[d]["self"])
    return {"added": sorted(d for d in nd if d not in od),
            "removed": sorted(d for d in od if d not in nd),
            "changed": changed,
            "contract_changed": sorted(d for d in both if nd[d]["contract"] != od[d]["contract"]),
            # definitions the commit did not write whose proof key changed all the same:
            # what the firewall lets through
            "key_only": sorted(d for d in both if nd[d]["key"] != od[d]["key"] and nd[d]["self"] == od[d]["self"]),
            "types_added": sorted(t for t in nt if t not in ot),
            "types_removed": sorted(t for t in ot if t not in nt),
            "types_changed": sorted(t for t in nt if t in ot and nt[t] != ot[t])}


def rust_functions(repo, commit, files):
    """{path: text} of the functions of `files` (under compiler/src) at
    `commit`, cut as bench/twin/index.py cuts them."""
    with tempfile.TemporaryDirectory() as d:
        kept = []
        for f in files:
            r = subprocess.run(["git", "-C", repo, "show", f"{commit}:compiler/src/{f}"], capture_output=True)
            if r.returncode != 0:
                continue
            p = os.path.join(d, "compiler", "src", f)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(r.stdout)
            kept.append(f)
        return index.rust_index(d, files=kept)


def rust_diff(repo, commit):
    files = [x[len("compiler/src/"):] for x in changed_paths(repo, commit, RUST_SRC) if x.endswith(".rs")]
    new = rust_functions(repo, commit, files)
    old = rust_functions(repo, commit + "^", files)
    return {"added": sorted(p for p in new if p not in old), "removed": sorted(p for p in old if p not in new),
            "changed": sorted(p for p in new if p in old and new[p] != old[p])}


def simple(path):
    return path.rsplit("::", 1)[-1]


def quantiles(xs):
    xs = sorted(xs)
    if not xs:
        return None
    q = lambda f: xs[min(len(xs) - 1, int(f * len(xs)))]  # noqa: E731
    return {"n": len(xs), "min": xs[0], "p25": q(0.25), "median": q(0.5), "p75": q(0.75), "p90": q(0.9), "max": xs[-1],
            "sum": sum(xs)}


def defs(args):
    head, commits = load(args.history)
    bmb = pin(args.work)
    reg = registered(args.history, bmb)
    repo = clone(args.work, "src-defs")
    src = lang_bmb.root()
    prev = ({}, {})
    # The same command continues a stopped survey: rows that are there are kept, and the
    # definitions of the last BMB commit among them are read again to diff against.
    rewrite_whole_lines(args.out)
    _, have = load(args.out)
    done = max((r["k"] for r in have), default=-1)
    last = [r for r in have if r.get("checks")]
    if last:
        checkout(repo, last[-1]["commit"])
        prev = reads(bmb, repo)
    with open(args.out, "a", encoding="utf-8") as out:
        if not have:
            out.write(json.dumps({"header": True, "what": "definition-level diff per commit", "registered": reg,
                                  "history_sha": sha(args.history), "machine": machine(args.work)}) + "\n")
        commits = [c for c in commits if c["k"] > done]
        for c in commits:
            row = {"k": c["k"], "commit": c["commit"]}
            if c["bmb"]:
                checkout(repo, c["commit"])
                files = sorted(glob.glob(os.path.join(repo, "selfhost", "*.bmb")))
                chk = subprocess.run([bmb, "check", *[os.path.relpath(f, repo) for f in files]], cwd=repo,
                                     capture_output=True, text=True)
                errors = [json.loads(x).get("code") for x in chk.stdout.splitlines()
                          if x.startswith("{") and '"severity":"error"' in x]
                now = reads(bmb, repo) if chk.returncode == 0 else None
                row.update(checks=chk.returncode == 0, errors=sorted(set(errors))[:10], files=len(files))
                if now is not None:
                    d = def_diff(prev, now)
                    nd = now[0]
                    row.update(defs=len(nd), types=len(now[1]),
                               kinds={k: sum(1 for x in nd.values() if x["kind"] == k) for k in ("fn", "spec fn", "proof fn")},
                               read_rows=sum(x["rows"] for x in nd.values()), bmb=d)
                    prev = now
            if c["rust_src"]:
                row["rust"] = rust_diff(src, c["commit"])
            if c["bmb"] and c["rust_src"] and "bmb" in row:
                b = {simple(p) for p in row["bmb"]["added"] + row["bmb"]["changed"]}
                r = {simple(p) for p in row["rust"]["added"] + row["rust"]["changed"]}
                row["both"] = sorted(b & r)
            if len(row) > 2:
                out.write(json.dumps(row) + "\n")
                out.flush()
    defs_summary(args.history, args.out)


def defs_summary(history, path, file=sys.stdout):
    _, commits = load(history)
    _, rows = load(path)
    by = {r["k"]: r for r in rows}
    b = [by[c["k"]] for c in commits if c["bmb"] and c["k"] in by]
    ok = [r for r in b if r.get("checks")]
    p = lambda *a: print(*a, file=file)  # noqa: E731
    p(f"BMB commits: {len(b)}; the fixed compiler checks {len(ok)} of them")
    for r in b:
        if not r.get("checks"):
            p(f"  does not check: k={r['k']} {r['commit'][:8]} {r.get('errors')}")
    wrote = [len(r["bmb"]["added"]) + len(r["bmb"]["changed"]) + len(r["bmb"]["removed"]) for r in ok]
    p("definitions written per commit (added + changed + removed):", quantiles(wrote))
    p("  of them changed (not added or removed):", quantiles([len(r["bmb"]["changed"]) for r in ok]))
    p("  key changed without being written:", quantiles([len(r["bmb"]["key_only"]) for r in ok]))
    p("  commits that change a type declaration:",
      sum(1 for r in ok if r["bmb"]["types_changed"] or r["bmb"]["types_removed"]),
      "; that add one:", sum(1 for r in ok if r["bmb"]["types_added"]))
    small = sum(1 for r in ok if len(r["bmb"]["added"]) <= 5)
    p(f"  commits that add at most 5 definitions: {small}; that add more than 50: "
      f"{sum(1 for r in ok if len(r['bmb']['added']) > 50)}")
    if ok:
        last = ok[-1]
        p(f"last tree: {last['defs']} definitions of the port ({last['kinds']}), {last['types']} types, "
          f"{last['read_rows'] / max(1, last['defs']):.1f} rows read per definition")
    tw = [by[c["k"]] for c in commits if c["bmb"] and c["rust_src"] and c["k"] in by and "both" in by[c["k"]]]
    p(f"twins (selfhost and compiler/src in one commit): {len(tw)}; "
      f"with a function name written on both sides: {sum(1 for r in tw if r['both'])}")
    share = [len(r["both"]) / max(1, len({simple(x) for x in r["bmb"]["added"] + r["bmb"]["changed"]})) for r in tw]
    p("  share of a twin's written BMB names that the Rust side wrote too:", quantiles([round(x, 2) for x in share]))


# -------------------------------------------------------- staleness (trunk)

def cherry(repo, base, commit, paths):
    """Cherry-picks `commit`'s change to `paths` onto the tree of `base` in
    `repo`'s working tree. True when it applies without a conflict."""
    checkout(repo, base)
    patch = subprocess.run(["git", "-C", repo, "diff", "--binary", f"{commit}^", commit, "--", *paths],
                           capture_output=True).stdout
    if not patch.strip():
        return True
    r = subprocess.run(["git", "-C", repo, "apply", "--3way", "--whitespace=nowarn", "-"], input=patch,
                       capture_output=True)
    return r.returncode == 0


def stale(args):
    """Commit k as if written W commits (of its own side) earlier: its base
    is the tree before the W preceding commits of that side. Counted: the
    change applies to that base as text; (BMB) the result checks; the W
    commits in between and the commit write no common definition."""
    head, commits = load(args.history)
    _, drows = load(args.defs)
    d = {r["k"]: r for r in drows}
    bmb = pin(args.work)
    repo = clone(args.work, "src-stale")
    windows = [int(x) for x in args.windows.split(",")]
    bs = [c for c in commits if c["bmb"]]
    rs = [c for c in commits if c["rust_crate"]]
    with open(args.out, "w", encoding="utf-8") as out:
        out.write(json.dumps({"header": True, "what": "staleness the history admits", "windows": windows,
                              "history_sha": sha(args.history), "machine": machine(args.work)}) + "\n")
        for side, seq, paths in (("bmb", bs, BMB_INPUTS), ("rust", rs, ["compiler"])):
            for i, c in enumerate(seq):
                for w in windows:
                    if i - w < 1:
                        continue
                    base = seq[i - w - 1]["commit"]
                    row = {"side": side, "k": c["k"], "window": w, "applies": cherry(repo, base, c["commit"], paths)}
                    if side == "bmb":
                        mine = d.get(c["k"], {}).get("bmb")
                        between = [d.get(x["k"], {}).get("bmb") for x in seq[i - w:i]]
                        if mine and all(between):
                            wr = lambda x: set(x["added"] + x["changed"] + x["removed"])  # noqa: E731
                            row["write_overlap"] = sorted(wr(mine) & set().union(*[wr(x) for x in between]))[:20]
                            row["disjoint"] = not (wr(mine) & set().union(*[wr(x) for x in between]))
                        if row["applies"]:
                            files = sorted(glob.glob(os.path.join(repo, "selfhost", "*.bmb")))
                            chk = subprocess.run([bmb, "check", *[os.path.relpath(f, repo) for f in files]], cwd=repo,
                                                 capture_output=True, text=True)
                            row["checks"] = chk.returncode == 0
                    out.write(json.dumps(row) + "\n")
                    out.flush()
    stale_summary(args.out)


def stale_summary(path, file=sys.stdout):
    head, rows = load(path)
    print("commit k written W commits of its side earlier (text cherry-pick onto that tree; no proof):", file=file)
    for side in ("bmb", "rust"):
        for w in head["windows"]:
            rs = [r for r in rows if r["side"] == side and r["window"] == w]
            if not rs:
                continue
            line = f"  {side:4} W={w}: {len(rs)} commits, applies {sum(1 for r in rs if r['applies'])}"
            if side == "bmb":
                line += (f", applies and checks {sum(1 for r in rs if r.get('checks'))}"
                         f", definition write sets disjoint {sum(1 for r in rs if r.get('disjoint'))}")
            print(line, file=file)


# ---------------------------------------------------------------------- run

def statuses(text):
    """Counts of the `status` values in the JSONL a proof command prints, the
    definitions that are not verified (every one, sorted: line 5 compares
    them between a kept and an empty cache), and the error codes."""
    count, bad, codes = {}, [], {}
    for line in text.splitlines():
        if not line.startswith("{"):
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if "status" in r:
            count[r["status"]] = count.get(r["status"], 0) + 1
            if r["status"] != "verified":
                bad.append([str(r.get("def") or r.get("path")), r["status"]])
        elif r.get("severity") == "error":
            codes[r.get("code")] = codes.get(r.get("code"), 0) + 1
    return count, sorted(bad), codes


def bmb_step(bmb, repo, cache, work, gate):
    """The B1 command on the tree in `repo`: (row fields)."""
    files = [os.path.relpath(f, repo) for f in sorted(glob.glob(os.path.join(repo, "selfhost", "*.bmb")))]
    stats = os.path.join(work, "stats.json")
    if os.path.exists(stats):
        os.remove(stats)
    os.makedirs(os.path.join(work, "out"), exist_ok=True)
    if gate == "build":
        cmd = [bmb, "build", "--cache", cache, "--stats", stats, *files, "-o", os.path.join(work, "out", "stage1")]
    else:
        cmd = [bmb, "verify", "--cache", cache, "--stats", stats, *files]
    cpu, wall, out, err, code = measure(cmd, cwd=repo)
    count, bad, codes = statuses(out)
    st = None
    if os.path.exists(stats):
        try:
            st = json.loads(open(stats, encoding="utf-8").read().strip().splitlines()[-1])
        except (ValueError, IndexError):
            st = None
    if isinstance(st, dict):
        # the lists of definition names become their lengths (a late tree has thousands)
        st = {k: (len(v) if isinstance(v, list) else v) for k, v in st.items()}
    row = {"ok": code == 0, "exit": code, "cpu": round(cpu, 3), "wall": round(wall, 3), "gate": gate,
           "files": len(files), "status": count, "stats": st, "unverified": bad}
    if code != 0:
        row.update(not_verified=bad[:8], errors=codes, stderr=err[-400:])
    return row


def tests_summary(text):
    passed = failed = ignored = 0
    for line in text.splitlines():
        if line.startswith("test result:"):
            w = line.replace(";", "").split()
            passed += int(w[w.index("passed") - 1])
            failed += int(w[w.index("failed") - 1])
            ignored += int(w[w.index("ignored") - 1])
    return passed, failed, ignored


def rust_step(repo, target):
    env = dict(os.environ, CARGO_TARGET_DIR=target, CARGO_TERM_COLOR="never")
    cwd = repo
    # The toolchain the commit pins is installed (if it is not) before anything is timed.
    rustc = subprocess.run(["rustc", "-V"], cwd=cwd, capture_output=True, text=True).stdout.strip()
    row = {"rustc": rustc, "cost": {}}
    ok = True
    for kind, cmd in (("build", ["cargo", "build", "--quiet", "--locked"]),
                      ("test_build", ["cargo", "test", "--no-run", "--quiet", "--locked"]),
                      ("tests", ["cargo", "test", "--quiet", "--locked"])):
        cpu, wall, out, err, code = measure(cmd, cwd=cwd, env=env)
        row["cost"][kind] = [round(cpu, 3), round(wall, 3), code]
        if kind == "tests":
            p, f, i = tests_summary(out)
            row.update(passed=p, failed=f, ignored=i)
            if code != 0:
                row["failing"] = [x.split()[1] for x in out.splitlines() if x.startswith("test ") and "FAILED" in x][:12]
        if code != 0:
            ok = False
            row.setdefault("stderr", err[-400:])
            if kind != "tests":
                break
    row["ok"] = ok
    row["cpu"] = round(sum(v[0] for v in row["cost"].values()), 3)
    row["wall"] = round(sum(v[1] for v in row["cost"].values()), 3)
    return row


def diff_step(repo):
    """The bd commands on the tree in `repo`: (row fields). `cpu` and `wall`
    are the differential tests alone; the reference build is in `cost`."""
    script, cases = os.path.join("scripts", "difftest.py"), os.path.join("tests", "port", "cases.json")
    if not (os.path.exists(os.path.join(repo, script)) and os.path.exists(os.path.join(repo, cases))):
        return {"ok": True, "absent": True, "cpu": 0.0, "wall": 0.0, "cost": {}, "cases": 0}
    # The commit's script finds the commit's compiler in the checkout's own target directory.
    env = {k: v for k, v in os.environ.items() if k not in ("CARGO_TARGET_DIR", "BMB", "LANG_BMB")}
    env["CARGO_TERM_COLOR"] = "never"
    row = {"cost": {}, "cases": 0, "cpu": 0.0, "wall": 0.0}
    cpu, wall, out, err, code = measure(["cargo", "build", "--quiet", "--locked"], cwd=repo, env=env)
    row["cost"]["ref_build"] = [round(cpu, 3), round(wall, 3), code]
    if code != 0:
        row.update(ok=False, exit=code, stderr=err[-400:])
        return row
    cpu, wall, out, err, code = measure([sys.executable, script, "run", cases], cwd=repo, env=env)
    row["cost"]["difftest"] = [round(cpu, 3), round(wall, 3), code]
    differing = []
    for line in out.splitlines():
        try:
            r = json.loads(line) if line.startswith("{") else None
        except ValueError:
            r = None
        if isinstance(r, dict) and "same" in r:
            row["cases"] += 1
            if not r["same"]:
                differing.append(r.get("name"))
        elif isinstance(r, dict) and "error" in r:
            differing.append("build " + str(r.get("build")))
    row.update(ok=code == 0, exit=code, cpu=round(cpu, 3), wall=round(wall, 3))
    if code != 0:
        row.update(differing=differing[:12], stderr=err[-400:])
    return row


def todo(commits, rows, arm, flag, start, upto):
    """The commits of `arm` still to measure, in order, and the commit to
    warm up on (the last commit of the side before the first of them, when
    the arm has no row yet)."""
    side = [c for c in commits if c[flag]]
    done = {r["k"] for r in rows if r["arm"] == arm and not r.get("noop") and not r.get("cut")}
    want = [c for c in side if c["k"] >= start and (upto is None or c["k"] <= upto) and c["k"] not in done]
    warm = None
    if want and not done:
        before = [c for c in side if c["k"] < want[0]["k"]]
        warm = before[-1] if before else None
    return want, warm


STOPPED = 75  # the exit code of a run stopped by W/STOP (EX_TEMPFAIL)


def stop_requested(work):
    return os.path.exists(os.path.join(work, "STOP"))


def snapshot(cache):
    """A copy of the b1 cache as it is before a row (outside the timed
    command), so that a row cut off by a kill can be redone from the same
    cache: the cut command may have stored some of that commit's proofs."""
    before = cache + ".before"
    shutil.rmtree(before, ignore_errors=True)
    if os.path.isdir(cache):
        shutil.copytree(cache, before, symlinks=True)
    return before


def cut_rows(work, emit):
    """At the start of a run: a row that was being measured when the last run
    was killed (W/inprogress.json) is recorded as a `cut` row, and for b1
    the cache is put back as it was before that row. The commit is measured
    again. The cargo target directory of `rust` and the checkout of `bd` are
    not put back (too large to copy at every row): the redone row says
    `after_cut` and the report lists it."""
    marker = os.path.join(work, "inprogress.json")
    if not os.path.exists(marker):
        return set()
    try:
        m = json.loads(open(marker, encoding="utf-8").read())
    except ValueError:
        os.remove(marker)
        return set()
    restored = None
    if m["arm"] == "b1":
        cache, before = m["cache"], m["cache"] + ".before"
        shutil.rmtree(cache, ignore_errors=True)
        if os.path.isdir(before):
            shutil.copytree(before, cache, symlinks=True)
            restored = True
        else:
            restored = False   # the row was the first: the cache was empty before it
    emit({"arm": m["arm"], "k": m["k"], "commit": m["commit"], "cut": True, "started": m["started"],
          "cache_restored": restored, "load": os.getloadavg()[0]})
    os.remove(marker)
    return {(m["arm"], m["k"])} if m["arm"] in ("rust", "bd") else set()


def quiet(allow_load):
    """(1-minute load, seconds waited). A step that follows another (`defs`, or a
    run continued after a gate) finds the load of what ran before it, so it waits
    for the machine to be quiet, up to QUIET_WAIT, before it refuses."""
    waited = 0
    load_now = os.getloadavg()[0]
    while load_now > LOAD_MAX and not allow_load and waited < QUIET_WAIT:
        time.sleep(30)
        waited += 30
        load_now = os.getloadavg()[0]
    return load_now, waited


def run(args):
    head, commits = load(args.history)
    if head is None:
        sys.exit(f"real: no history in {args.history}")
    load_now, waited = quiet(args.allow_load)
    if load_now > LOAD_MAX and not args.allow_load:
        sys.exit(f"real run: the machine is loaded (1-minute load average {load_now:.2f} > {LOAD_MAX} "
                 f"after {waited} s); a timing run does not share the machine "
                 "(--allow-load for a run that is not a measurement)")
    bmb = pin(args.work)
    reg = registered(args.history, bmb)
    rewrite_whole_lines(args.out)
    _, rows = load(args.out)
    m = machine(args.work)
    with open(args.out, "a", encoding="utf-8") as out:
        def emit(row):
            out.write(json.dumps(row) + "\n")
            out.flush()
            os.fsync(out.fileno())
        emit({"header": True, "what": "real-history replay", "registered": reg,
              "note": ("the registered run (REGISTRATION.md; every hash of MANIFEST held)" if reg
                       else "PILOT: not the frozen history, or no MANIFEST"),
              "history": os.path.basename(args.history), "history_sha": sha(args.history),
              "first": head["first"], "last": head["last"], "from": args.start, "upto": args.upto,
              "arms": args.arms, "gate": args.gate, "rust_trigger": args.rust_trigger, "allow_load": bool(args.allow_load), "waited_for_load": waited, "machine": m,
              **lang_bmb.stamp()})
        after_cut = cut_rows(args.work, emit)
        marker = os.path.join(args.work, "inprogress.json")

        def step(arm, c, fields, measure_row, cache=None):
            """One row: stops before it when W/STOP exists; marks it in
            progress (and snapshots the b1 cache) so that a kill is seen."""
            if stop_requested(args.work):
                print(f"real run: stopped by {os.path.join(args.work, 'STOP')} before {arm} k={c['k']}", flush=True)
                sys.exit(STOPPED)
            if cache is not None:
                snapshot(cache)
            with open(marker, "w", encoding="utf-8") as f:
                json.dump({"arm": arm, "k": c["k"], "commit": c["commit"], "cache": cache,
                           "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, f)
            row = {"arm": arm, "k": c["k"], "commit": c["commit"], **fields}
            if (arm, c["k"]) in after_cut:
                row["after_cut"] = True
            row.update(load=os.getloadavg()[0], **measure_row())
            emit(row)
            os.remove(marker)

        for arm in args.arms.split(","):
            if arm == "b1":
                repo = clone(args.work, "src-b1")
                cache = os.path.join(args.work, "cache-b1")
                want, warm = todo(commits, rows, "b1", "bmb", args.start, args.upto)
                if want and warm is None and not os.path.isdir(cache):
                    # Continued without the cache (the work directory was lost): warm up again
                    # on the commit before, so that the next row does not start cold.
                    before = [c for c in commits if c["bmb"] and c["k"] < want[0]["k"]]
                    warm = before[-1] if before else None
                if warm is not None and not os.path.isdir(cache):
                    checkout(repo, warm["commit"])
                    step("b1", warm, {"initial": True}, lambda: bmb_step(bmb, repo, cache, args.work, args.gate),
                         cache=cache)
                for c in want:
                    checkout(repo, c["commit"])
                    step("b1", c, {}, lambda: bmb_step(bmb, repo, cache, args.work, args.gate), cache=cache)
                if args.noop and os.path.isdir(cache) and not any(r.get("noop") for r in rows if r["arm"] == "b1"):
                    last = [c for c in commits if c["bmb"] and (args.upto is None or c["k"] <= args.upto)][-1]
                    checkout(repo, last["commit"])
                    step("b1", last, {"noop": True}, lambda: bmb_step(bmb, repo, cache, args.work, args.gate),
                         cache=cache)
            elif arm == "b0":
                repo = clone(args.work, "src-b0")
                at = b0_commits(args.b0_at)
                done = {r["k"] for r in rows if r["arm"] == "b0" and not r.get("cut")}
                for c in commits:
                    if c["k"] in at and c["bmb"] and c["k"] not in done:
                        cache = os.path.join(args.work, "cache-b0")
                        shutil.rmtree(cache, ignore_errors=True)
                        checkout(repo, c["commit"])
                        step("b0", c, {}, lambda: bmb_step(bmb, repo, cache, args.work, args.gate))
                        shutil.rmtree(cache, ignore_errors=True)
            elif arm == "bd":
                repo = clone(args.work, "src-bd")
                want, _ = todo(commits, rows, "bd", "bmb", args.start, args.upto)
                for c in want:
                    # `target/` is not tracked: the checkout keeps it, as a developer's tree does.
                    checkout(repo, c["commit"])
                    step("bd", c, {}, lambda: diff_step(repo))
            elif arm == "rust":
                repo = clone(args.work, "src-rust")
                target = os.path.join(args.work, "target-rust")
                want, warm = todo(commits, rows, "rust", "rust_crate" if args.rust_trigger == "crate" else "rust",
                                  args.start, args.upto)
                if want and not os.path.isdir(target):
                    # The crate is older than the range: the warm-up is the tree before the first measured commit.
                    w = warm["commit"] if warm is not None else want[0]["commit"] + "^"
                    checkout(repo, w)
                    step("rust", {"k": warm["k"] if warm is not None else -1, "commit": w}, {"initial": True},
                         lambda: rust_step(repo, target))
                for c in want:
                    checkout(repo, c["commit"])
                    step("rust", c, {}, lambda: rust_step(repo, target))
            else:
                sys.exit(f"real: unknown arm {arm}")


def b0_commits(spec):
    """The commits `--b0-at` names: `K,K..`, or `types:DEFS.jsonl` for every
    commit whose row of `real.py defs` adds, changes or removes a type
    declaration (the audited commits of line 5)."""
    if not spec:
        return set()
    if spec.startswith("types:"):
        _, rows = load(spec[len("types:"):])
        return {r["k"] for r in rows
                if r.get("bmb") and (r["bmb"]["types_added"] or r["bmb"]["types_changed"] or r["bmb"]["types_removed"])}
    return {int(x) for x in spec.split(",")}


def reuse_audit(rows):
    """Line 5. For every commit that has a b0 row and a b1 row of the same
    gate: the definitions b0 (empty cache) does not verify and b1 (kept
    cache) does. One such definition refutes the line; so does a tree b1
    passes and b0 fails. Returns (audited, exercised, refuting, unread):
    commits compared, those where b0 left any definition unverified (only
    there can the comparison fail), [(k, definition or None)], and commits
    whose rows predate the per-definition record."""
    b1 = {(r["k"], r.get("gate", "build")): r for r in rows
          if r["arm"] == "b1" and not r.get("initial") and not r.get("noop")}
    audited = exercised = unread = 0
    refuting = []
    for r in rows:
        if r["arm"] != "b0":
            continue
        k = (r["k"], r.get("gate", "build"))
        if k not in b1:
            continue
        if "unverified" not in r or "unverified" not in b1[k]:
            unread += 1
            continue
        audited += 1
        cold = {d for d, _ in r["unverified"]}
        warm = {d for d, _ in b1[k]["unverified"]}
        if cold or not r["ok"]:
            exercised += 1
        refuting += [(r["k"], d) for d in sorted(cold - warm)]
        if b1[k]["ok"] and not r["ok"] and not (cold - warm):
            refuting.append((r["k"], None))
    return audited, exercised, refuting, unread


# -------------------------------------------------------------------- table

ACCOUNTS = ("B1", "B1p", "Bd", "R1", "R1c", "Rbt", "Rb", "Rtb", "Rtr")
KINDS = {"R1": ("build", "test_build", "tests"), "R1c": ("build", "test_build", "tests"),
         "Rbt": ("build", "test_build"), "Rb": ("build",), "Rtb": ("test_build",), "Rtr": ("tests",)}


def account(rows, name, by):
    """{k: (cpu, wall)} under an account. B1: the b1 rows. From the rust
    rows: R1 (build, test build and every test at every commit that changes
    a Rust input), R1c (the same at the commits that change the crate itself,
    not only files its tests or its build script read: the cheaper reading
    of "an input changed", and the one the verdict lines use), Rbt (the two
    builds, no test run), Rb (`cargo build`). Bd: the bd rows, the port's
    differential tests without the reference build (0 at a commit that has
    no such tests yet)."""
    out = {}
    for r in rows:
        if r.get("initial") or r.get("noop"):
            continue
        if name in ("B1", "B1p") and r["arm"] == "b1":
            # B1: the gate and the build in one command. B1p: a replay with
            # `--gate verify`, the proof gate alone (no product build).
            if (r.get("gate", "build") == "verify") == (name == "B1p"):
                out[r["k"]] = (r["cpu"], r["wall"])
        elif name == "Bd" and r["arm"] == "bd":
            out[r["k"]] = (r["cpu"], r["wall"])
        elif r["arm"] == "rust" and name in KINDS:
            if name != "R1" and not by[r["k"]]["rust_crate"]:   # every account but R1 is over the crate's commits
                continue
            out[r["k"]] = (sum(r["cost"][x][0] for x in KINDS[name] if x in r["cost"]),
                           sum(r["cost"][x][1] for x in KINDS[name] if x in r["cost"]))
    return out


SUBSETS = [("all commits", lambda c, k0: True),
           ("twins (selfhost and compiler/src in one commit)", lambda c, k0: c["bmb"] and c["rust_src"]),
           ("after the port was complete", lambda c, k0: k0 is not None and c["k"] > k0)]


def verdict(cb, cr):
    if not cr:
        return "no Rust cost"
    x = cb / cr
    if BAND[0] <= x <= BAND[1]:
        return f"ratio {x:.3f}: cannot be judged (host variation)"
    return f"ratio {x:.3f}: " + ("BMB dearer" if x > 1 else "BMB cheaper")


def table(args, file=sys.stdout):
    p = lambda *a: print(*a, file=file)  # noqa: E731
    heads, rows = [], []
    for path in args.results:
        h, r = load(path)
        heads.append(h)
        rows += r
    cuts = [r for r in rows if r.get("cut")]
    rows = [r for r in rows if not r.get("cut")]
    hist = args.history or os.path.join(HERE, "history.jsonl")
    _, commits = load(hist)
    by = {c["k"]: c for c in commits}
    registered = all(h and h.get("registered") for h in heads)
    p("Real-history replay" + ("" if registered else " -- PILOT: not a registered run, not to be used for a claim"))
    for h in heads:
        if not h:
            continue
        ms = [h["machine"]] + [c["machine"] for c in h["continued"]]
        cpus = sorted({str(m["cpu"]) for m in ms})
        p(f"  compiler {h['machine']['bmb_commit']} (binary sha256 {str(h['machine']['bmb_sha'])[:12]}), "
          f"{'; '.join(cpus)}, {h['machine']['cpus']} cpus, harness {h['machine']['harness']}, "
          f"bench commit {str(h['machine']['commit'])[:8]}{' +dirty' if h['machine']['dirty'] else ''}, "
          f"{len(ms)} start(s), highest load at a start {max(m['load'] for m in ms):.2f}")
    for r in cuts:
        p(f"  cut: {r['arm']} k={r['k']} (started {r['started']}), measured again"
          + ("; cache put back" if r.get("cache_restored") else ""))
    for r in rows:
        if r.get("after_cut"):
            p(f"  after a cut: {r['arm']} k={r['k']} ran on what the cut left in its directory")
    b1 = [r for r in rows if r["arm"] == "b1" and not r.get("initial") and not r.get("noop")
          and r.get("gate", "build") == "build"]
    ru = [r for r in rows if r["arm"] == "rust" and not r.get("initial")]
    bd = [r for r in rows if r["arm"] == "bd"]
    if bd:
        have = [r for r in bd if not r.get("absent")]
        bad = [r for r in have if not r["ok"]]
        p(f"bd: {len(bd)} commits, {len(have)} have differential tests ({sum(r['cases'] for r in have)} case runs), "
          f"{len(have) - len(bad)} pass them with the commit's own compiler; reference builds "
          f"{sum(r['cost']['ref_build'][0] for r in have):.1f} CPU s (not charged)")
        for r in bad[:12]:
            p(f"    fails: k={r['k']} {r['commit'][:8]} exit {r.get('exit')} {r.get('differing')}")
    if b1:
        bad = [r for r in b1 if not r["ok"]]
        p(f"b1: {len(b1)} commits, {len(b1) - len(bad)} pass the gate ({b1[0]['gate']}) with the fixed compiler")
        for r in bad[:12]:
            p(f"    fails: k={r['k']} {r['commit'][:8]} exit {r['exit']} {r.get('errors') or ''} {r.get('not_verified')}")
    if ru:
        bad = [r for r in ru if not r["ok"]]
        p(f"rust: {len(ru)} commits, {len(ru) - len(bad)} build and pass their tests here")
        for r in bad[:12]:
            p(f"    fails: k={r['k']} {r['commit'][:8]} failed tests {r.get('failed')} {r.get('failing', [])[:4]}")
    ks = {a: account(rows, a, by) for a in ACCOUNTS}
    spans = [ks[a] for a in ("B1", "R1") if ks[a]]
    common_lo = max((min(v) for v in spans), default=None)
    common_hi = min((max(v) for v in spans), default=None)
    if b1 and ru:
        p(f"commits both arms cover: k = {common_lo}..{common_hi} (sums below are over this span; a side pays "
          "nothing at a commit that changes none of its inputs)")
    for name, pred in SUBSETS:
        if name.startswith("after") and args.complete is None:
            continue
        sel = [k for k in by if pred(by[k], args.complete) and (common_lo is None or common_lo <= k <= common_hi)]
        p(f"\n{name}: {len(sel)} commits")
        tot = {}
        for a in ACCOUNTS:
            hit = [ks[a][k] for k in sel if k in ks[a]]
            tot[a] = (sum(x[0] for x in hit), sum(x[1] for x in hit), len(hit))
            if hit:
                p(f"  {a:4} {len(hit):4} measured commits   CPU {tot[a][0]:10.1f} s   wall {tot[a][1]:10.1f} s")
        if tot["B1"][2] and tot["R1c"][2]:
            p(f"  line 1, C_B1 / C_R1c (refuted at 1 or above):                 {verdict(tot['B1'][0], tot['R1c'][0])}")
            p(f"  line 2, C_B1 / C_Rbt (below 1: holds whatever tests Rust selects): {verdict(tot['B1'][0], tot['Rbt'][0])}")
            p(f"  wall, B1 / R1c: {tot['B1'][1] / tot['R1c'][1]:.3f}")
        # The lines again with the output oracle charged to BMB, over the
        # commits where both BMB replays have a row (a missing bd row is not
        # read as a cost of zero).
        with_d = [k for k in sel if k in ks["B1"] and k in ks["Bd"]]
        if with_d and len(with_d) == tot["B1"][2] and tot["R1c"][2]:
            d = tot["B1"][0] + tot["Bd"][0]
            p(f"  with the differential tests (Bd {tot['Bd'][0]:.1f} CPU s), line 1, (C_B1 + C_Bd) / C_R1c:  "
              f"{verdict(d, tot['R1c'][0])}")
            p(f"  with the differential tests, line 2, (C_B1 + C_Bd) / C_Rbt:  {verdict(d, tot['Rbt'][0])}")
        elif tot["Bd"][2]:
            p(f"  with the differential tests: not judged, bd covers {len(with_d)} of the {tot['B1'][2]} b1 commits")
        both = [k for k in sel if k in ks["B1"] and k in ks["B1p"]]
        if both and tot["R1c"][2]:
            # by component, over the commits where the proof-only replay and
            # the gate-and-build replay both have a row
            proof = sum(ks["B1p"][k][0] for k in both)
            whole = sum(ks["B1"][k][0] for k in both)
            p(f"  by component, CPU s: BMB proof {proof:.1f}, BMB product build (B1 less the proof-only replay, "
              f"{len(both)} commits) {whole - proof:.1f}; Rust product build {tot['Rb'][0]:.1f}, "
              f"test build {tot['Rtb'][0]:.1f}, test run {tot['Rtr'][0]:.1f}")
            no_build = tot["Rtb"][0] + tot["Rtr"][0]
            p(f"  without the product build, proof / (test build + test run): {verdict(tot['B1p'][0], no_build)}")
            p(f"  proof / test build (no test run): {verdict(tot['B1p'][0], tot['Rtb'][0])}")
            if all(k in ks["Bd"] for k in both) and len(both) == tot["B1p"][2]:
                p("  with the differential tests, line 3, (proof + Bd) / (test build + test run):  "
                  f"{verdict(tot['B1p'][0] + tot['Bd'][0], no_build)}")
    for r in rows:
        if r.get("noop"):
            p(f"\nb1 ({r.get('gate', 'build')}) again on an unchanged tree (k={r['k']}): CPU {r['cpu']:.1f} s, wall {r['wall']:.1f} s")
        if r["arm"] == "b0":
            p(f"\nb0 (empty cache) at k={r['k']}: CPU {r['cpu']:.1f} s, wall {r['wall']:.1f} s, ok {r['ok']}")
    audited, exercised, refuting, unread = reuse_audit(rows)
    if audited or unread:
        p(f"\nline 5, the kept cache against an empty one: {audited} commits compared, definition by definition"
          + (f" ({unread} more have rows without the per-definition record)" if unread else ""))
        if refuting:
            p(f"  REFUTED: {len(refuting)} verdict(s) of the kept cache that the empty cache does not give")
            for k, d in refuting[:20]:
                p(f"    k={k} " + (d if d is not None else "the tree passes with the kept cache and fails with an empty one"))
        elif audited and not exercised:
            p("  not exercised: the empty cache verified every definition at every one of them, so the two agree "
              "whether or not a reuse was wrong")
        elif audited:
            p(f"  holds: at {exercised} of them the empty cache left a definition unverified, and the kept cache "
              "verified none of those")
    if b1:
        p("\nb1 per commit, CPU seconds:", quantiles([round(r["cpu"], 1) for r in b1]))
    if ru:
        p("rust per commit, CPU seconds (R1):", quantiles([round(r["cpu"], 1) for r in ru]))
        p("rust per commit, CPU seconds (builds only):",
          quantiles([round(sum(r["cost"][x][0] for x in ("build", "test_build") if x in r["cost"]), 1) for r in ru]))


# --------------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("survey")
    s.add_argument("--out", required=True)
    s.add_argument("--first", default=FIRST)
    s.add_argument("--last", default=LAST)
    s = sub.add_parser("defs")
    s.add_argument("history")
    s.add_argument("--work", required=True)
    s.add_argument("--out", required=True)
    s = sub.add_parser("stale")
    s.add_argument("history")
    s.add_argument("defs")
    s.add_argument("--work", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--windows", default="1,2,4,8")
    s = sub.add_parser("run")
    s.add_argument("history")
    s.add_argument("--work", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--arms", default="b1,rust")
    s.add_argument("--from", dest="start", type=int, default=0)
    s.add_argument("--upto", type=int)
    s.add_argument("--b0-at")
    s.add_argument("--noop", action="store_true")
    s.add_argument("--gate", choices=("build", "verify"), default="build")
    s.add_argument("--allow-load", action="store_true")
    s.add_argument("--rust-trigger", choices=("any", "crate"), default="any",
                   help="run the rust arm at every commit that changes a Rust input (accounts R1 and R1c), "
                        "or only at those that change the crate (R1c alone)")
    s = sub.add_parser("table")
    s.add_argument("results", nargs="+")
    s.add_argument("--history")
    s.add_argument("--complete", type=int, help="k of the commit that completed the port")
    s = sub.add_parser("summary")
    s.add_argument("history")
    s.add_argument("--defs")
    s.add_argument("--stale")
    args = ap.parse_args(argv)
    if args.cmd == "summary":
        if args.defs:
            defs_summary(args.history, args.defs)
        if args.stale:
            stale_summary(args.stale)
        return
    {"survey": survey, "defs": defs, "stale": stale, "run": run, "table": table}[args.cmd](args)


if __name__ == "__main__":
    main()
