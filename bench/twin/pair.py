#!/usr/bin/env python3
"""Port-twin harness (ADR-0104).

One task, two arms and a control, the same statement, model and tool-call budget:

  bmb   a BMB workspace through `bmb mcp --write-tool` (maps, queries, `write`,
        `verify`, `build`; the transaction tools hidden, ADR-0101)
  rust  the same program as a Rust crate through file tools: list_dir,
        read_file (line ranges), grep, write_file, edit_file, cargo_build,
        cargo_test (no shell); under a tool condition that says so, `rename`
        through rust-analyzer (`ra.py`)

  unlearned  a control (ADR-0154 decision 2): the Rust crate with its keywords
        and library names renamed, through the Rust arm's tools on the renamed
        surface (`unlearned.py`); built and judged as the Rust arm is, on the
        crate the surface maps back to

A twin is a fixture directory with `bmb/*.bmb`, `rust/` (a crate) and
`corpus/NAME.in` with `NAME.out`: both programs read standard input and must
print the `.out` bytes (the differential corpus of the port, ADR-0037). The
port twin of 3P (stage0 and its BMB port) has the same shape; `stk` is the
small fixture the gate runs.

Task kinds (JSON files under tasks/):

  comprehend  `answer` with definition paths (`module::name` in both arms);
              judged by precision and recall against `truth`
  change      a behaviour-preserving refactoring or a feature; judged after the
              session, hidden from the agent:
                1. build: `bmb build` (every obligation proved) / `cargo build`
                   and `cargo test`
                2. corpus: every case prints its expected bytes (the fixture
                   corpus, plus the task's own `cases`)
                3. scope: the definitions that changed, appeared or went are
                   within `scope` (BMB: nameless identity hashes of `bmb hash`;
                   Rust: the text of each top-level item, anything outside an
                   item counts as `module::<rest>`)

Agents: `oracle` replays the task's scripted calls for the arm, and so does
each of its `weak` controls (the gate: every oracle succeeds, every weak
control fails the check it names: answer, build, corpus, scope or done:
a task's `must_change` lists the definitions the change must touch, and a
control that does nothing fails it);
`openai:MODEL` and `anthropic:MODEL` run a real model (ADR-0066).

  pair.py check [--tasks DIR] [--only ID..] [--arms bmb rust] [--jobs N]
                [--log F.jsonl]             twins agree on the corpus, oracles
                                            pass, weak controls fail (the gate)
  pair.py run --agent KIND [--arms bmb rust] [--tasks DIR] [--only ID..]
              [--out F.jsonl]               sessions, one JSON row each

Cost as in BNB: every tool response counts, tokens = ceil(bytes/4) (ADR-0021).

Python 3 standard library only.
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
ROOT = os.path.dirname(BENCH)
sys.path.append(os.path.join(ROOT, "bench"))
import lang_bmb  # noqa: E402
sys.path.insert(0, os.path.join(BENCH, "m1"))
import harness  # noqa: E402
sys.path.insert(0, HERE)
import index  # noqa: E402
import ra  # noqa: E402

MAX_TOOL_CALLS = 60
RUN_TIMEOUT = 20  # seconds per corpus case
CARGO_TIMEOUT = 600
OUTPUT_LIMIT = 20000
WRITE_LIMIT = 200000
# `tx_rename` and `tx_expect` exist only under `--rename-ops`; without `tx_begin` they are of no use.
HIDDEN = ["tx_begin", "tx_unit", "tx_put", "tx_remove", "tx_remove_unit", "tx_commit", "tx_abort", "tx_rename",
          "tx_expect"]


# The compiler of the repository fixture at work (`use_compiler_of`); None
# is the compiler of the sessions.
_AT = None


def bmb_bin():
    return _AT or harness.bmb_bin()


def use_compiler_of(task):
    """A repository fixture is read by the compiler built at its own commit
    (`reference_bin`: the same build that gives the corpus its expected
    bytes). The sources of a commit and the compiler that reads them are
    one pair: the language gets stricter, and a later compiler rejects
    programs an earlier one accepted (the port at the commit of `gate-d`
    has a line that E0410 rejects since ADR-0195), so a frozen set read by
    the compiler of the day stops building. Any other fixture is read by
    the compiler of the sessions."""
    spec = repo_fixture(task["fixture"]) if task.get("commit") else None
    globals()["_AT"] = reference_bin(task["commit"], spec["rust"]) if spec else None


def proof_bin():
    """The compiler that proves the BMB side of a repository fixture:
    the compiler of the fixture's commit where one is in use
    (`use_compiler_of`, an optimized build), else `BMB_PROOF_BMB` where it
    is set (the check sets it to the optimized build of the same sources),
    else the compiler of the sessions. The
    proofs are the same; the debug build takes about ten times as long to
    write the queries, which put a first build of a fixture's cache past the
    limit of a job where no cache was kept."""
    return _AT or os.environ.get("BMB_PROOF_BMB") or bmb_bin()


# ---------- fixtures ----------

def fixture_dir(name):
    return os.path.join(HERE, "fixtures", name)


def corpus(name):
    """[(case, input bytes, expected bytes)] of a fixture, sorted by name."""
    d = os.path.join(fixture_dir(name), "corpus")
    out = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".in"):
            case = f[:-3]
            with open(os.path.join(d, f), "rb") as a, open(os.path.join(d, case + ".out"), "rb") as b:
                out.append((case, a.read(), b.read()))
    return out


def task_cases(task):
    cases = corpus(task["fixture"]) if task.get("fixture_corpus", True) else []
    for c in task.get("cases", []):
        cases.append((c["name"], c["in"].encode(), c["out"].encode()))
    return cases


def strip_comments(text, docs=False, inner=True):
    """Rust source without its comments (ADR-0106): `//` and `///` lines and
    tails, `/* */` blocks (nested) and `/** */`, except the module's inner
    doc `//!`, which mirrors the BMB unit's `#[summary]`. With `docs` the
    outer doc lines `///` stay too (ADR-0118: they mirror the definition
    summaries of the BMB arm). Without `inner` the `//!` lines go as well
    (the condition `bare`). Strings, byte
    strings, raw strings (`r#".."#`), chars and lifetimes are kept as they
    are. A line left empty by a removed comment goes; other lines lose
    their trailing spaces."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if (inner and text.startswith("//!", i)) or (docs and text.startswith("///", i) and not text.startswith("////", i)):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(text[i:j])
            i = j
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            out.append("\0")  # a removed comment: its line may go
        elif text.startswith("/*", i):
            depth, i = 1, i + 2
            while i < n and depth:
                if text.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif text.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
            out.append("\0")
        elif (m := re.compile(r'b?r(#*)"').match(text, i)) and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            end = text.find('"' + m.group(1), m.end())
            end = n if end < 0 else end + 1 + len(m.group(1))
            out.append(text[i:end])
            i = end
        elif c == '"' or (c == "b" and text.startswith('b"', i) and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_"))):
            j = i + (2 if c == "b" else 1)
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c == "'":
            # A char (`'x'`, `'\n'`, `'\u{..}'`, `b'x'` reaches here at its
            # quote) or a lifetime (`'a`, no closing quote right after).
            m = re.compile(r"'(?:\\(?:u\{[0-9a-fA-F]+\}|x[0-9a-fA-F]{2}|.)|[^\\'\n])'").match(text, i)
            j = m.end() if m else i + 1
            out.append(text[i:j])
            i = j
        else:
            out.append(c)
            i += 1
    lines = []
    for ln in "".join(out).split("\n"):
        if "\0" in ln:
            ln = ln.replace("\0", "").rstrip()
            if not ln.strip():
                continue
        lines.append(ln)
    return "\n".join(lines)


def strip_crate(crate, docs=False, inner=True):
    """Every `.rs` file of `crate` through `strip_comments`."""
    for d, _, files in os.walk(crate):
        for f in files:
            if f.endswith(".rs"):
                p = os.path.join(d, f)
                with open(p, encoding="utf-8") as h:
                    text = h.read()
                with open(p, "w", encoding="utf-8") as h:
                    h.write(strip_comments(text, docs, inner))


# The documentation condition (ADR-0118, ADR-0106):
#   summary  the measured one: definition summaries in the BMB arm, the same
#            text as `///` in the Rust arm; other comments stripped
#   none     no definition documentation in either arm (the unit summaries
#            and `//!` stay)
#   all      the control: the Rust crate as written, the BMB arm as `summary`
#   bare     `none` without the module documentation: no `//!` in the Rust
#            crate, and each BMB unit's summary (which the language requires)
#            is the unit's own name. The condition of the unlearned control
#            set, whose `//!` lines name the language the arm hides
#
# The port twin's measured condition is `none` (ADR-0144: its summaries and
# stage0's `///` are not the same text); `PAIR_DOCS` overrides either.
DOCS = os.environ.get("PAIR_DOCS", "summary")
if DOCS not in ("summary", "none", "all", "bare"):
    raise SystemExit(f"PAIR_DOCS={DOCS!r}: summary, none, all or bare")


def strip_rust(crate, docs):
    """The Rust crate in the documentation condition `docs`."""
    if docs != "all":
        strip_crate(crate, docs=docs == "summary", inner=docs != "bare")


def docs_of(fixture):
    """The documentation condition of a session on `fixture`."""
    if "PAIR_DOCS" not in os.environ and repo_fixture(fixture):
        return "none"
    return DOCS


UNIT_SUMMARY = re.compile(r'^#\[summary\("(?:\\.|[^"\\])*"\)\]\n(mod ([A-Za-z_][A-Za-z0-9_]*) )', re.M)


def strip_summaries(text, units=False):
    """BMB source without its definition summaries: the `///` lines go (a
    fixture writes them in that form, `doc_parity`) and the `#[summary(..)]`
    lines of definitions (the normal form's, as the port is written). A
    unit's own summary, at the start of a line, stays; with `units` it says
    only the unit's name (a unit without a summary does not check)."""
    text = "".join(ln for ln in text.splitlines(keepends=True)
                   if not ln.lstrip().startswith("///") and not re.match(r"\s+#\[summary\(", ln))
    if units:
        text, n = UNIT_SUMMARY.subn(lambda m: f'#[summary("{m.group(2)}")]\n{m.group(1)}', text)
        if n != len(re.findall(r"^mod ", text, re.M)):
            raise RuntimeError("a unit whose summary is not one line above its `mod`")
    return text


def bmb_sources(src, dest, docs):
    """The fixture's `.bmb` files for condition `docs`: as written, or copies
    under `dest` without definition summaries."""
    files = sorted(f for f in os.listdir(src) if f.endswith(".bmb"))
    if docs not in ("none", "bare"):
        return [os.path.join(src, f) for f in files]
    os.makedirs(dest, exist_ok=True)
    out = []
    for f in files:
        with open(os.path.join(src, f), encoding="utf-8") as h:
            text = h.read()
        out.append(os.path.join(dest, f))
        with open(out[-1], "w", encoding="utf-8") as h:
            h.write(strip_summaries(text, units=docs == "bare"))
    return out


def materialize(task, arm, dest):
    """The arm's starting copy of the fixture under `dest`, in the
    documentation condition `DOCS`: a workspace (`bmb import`) or a crate.
    A task with `commit` takes the fixture from that
    commit (`git archive`), so a task replays a fixed state."""
    use_compiler_of(task)
    spec = repo_fixture(task["fixture"])
    if spec:
        return materialize_repo(task, arm, dest, spec[arm])
    src = os.path.join(fixture_dir(task["fixture"]), arm)
    if task.get("commit"):
        rel = os.path.relpath(src, ROOT)
        tmp = tempfile.mkdtemp(prefix="pair-src-")
        tar = subprocess.run(["git", "archive", task["commit"], rel],
                             cwd=lang_bmb.repository_of(task["commit"], ROOT), capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
        src = os.path.join(tmp, rel)
    if arm == "bmb":
        files = bmb_sources(src, tempfile.mkdtemp(prefix="pair-bmb-"), DOCS)
        r = subprocess.run([bmb_bin(), "import", dest, *files], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"bmb import failed: {r.stdout}{r.stderr}")
    else:
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns("target"))
        strip_rust(dest, DOCS)
    return dest


def repo_fixture(name):
    """The spec of a fixture that is part of the repository itself
    (`fixtures/NAME/fixture.json`: the port twin, ADR-0104), or None."""
    f = os.path.join(fixture_dir(name), "fixture.json")
    if not os.path.exists(f):
        return None
    with open(f, encoding="utf-8") as h:
        return json.load(h)


def materialize_repo(task, arm, dest, spec):
    """The arm's copy of a repository fixture at the task's commit: the
    BMB directory imported as a workspace, or the listed files of the Rust
    crate under `dest/src`."""
    docs = docs_of(task["fixture"])
    tmp = tempfile.mkdtemp(prefix="pair-src-")
    try:
        tar = subprocess.run(["git", "archive", task["commit"], spec["dir"]], cwd=lang_bmb.root(), capture_output=True,
                             check=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
        src = os.path.join(tmp, spec["dir"])
        if arm == "bmb":
            files = bmb_sources(src, os.path.join(tmp, "stripped"), docs)
            r = subprocess.run([bmb_bin(), "import", dest, *files], capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"bmb import failed: {r.stdout}{r.stderr}")
            # Every definition proved, so a session pays for what it
            # changes (the tools and the judge read `.bmb-cache`), and a
            # question's session that asks for the proof status does not
            # prove the port first (twenty minutes).
            shutil.copytree(proof_cache(task["commit"], spec), os.path.join(dest, ".bmb-cache"))
        elif task["kind"] == "change":
            # The whole crate (it must build), with what its build reads
            # from outside it, beside it.
            shutil.copytree(src, dest, ignore=shutil.ignore_patterns("target", "tests"))
            for rel in spec.get("beside", []):
                tar = subprocess.run(["git", "archive", task["commit"], rel], cwd=lang_bmb.root(), capture_output=True,
                                     check=True).stdout
                subprocess.run(["tar", "-x", "-C", os.path.dirname(dest)], input=tar, check=True)
            strip_rust(dest, docs)
        else:
            for f in spec["files"]:
                os.makedirs(os.path.dirname(os.path.join(dest, f)), exist_ok=True)
                shutil.copy(os.path.join(src, f), os.path.join(dest, f))
            strip_rust(dest, docs)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest


def twin_dir(commit, *parts):
    """Where what is computed once per commit of a repository fixture is
    kept: `$PAIR_CACHE/COMMIT/..` (default `~/.cache/bmb/twin`). Outside
    the repository: its copy of the crate must not be a member of the
    repository's cargo workspace."""
    base = os.environ.get("PAIR_CACHE", os.path.join(os.path.expanduser("~"), ".cache", "bmb", "twin"))
    return os.path.join(base, commit, *parts)


def commit_tree(commit, paths):
    """`paths` of the repository at `commit`, extracted once."""
    d = twin_dir(commit, "tree")
    # What was extracted is written down: that a path exists does not say
    # it is whole (a corpus file under `compiler/` comes before the crate).
    listed = twin_dir(commit, "tree.paths")
    have = set()
    if os.path.exists(listed):
        with open(listed, encoding="utf-8") as h:
            have = set(h.read().split("\n"))
    need = [p for p in paths if p not in have and not any(p.startswith(q + "/") for q in have if q)]
    if need:
        os.makedirs(d, exist_ok=True)
        tar = subprocess.run(["git", "archive", commit, *need], cwd=lang_bmb.root(), capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", d], input=tar, check=True)
        with open(listed, "w", encoding="utf-8") as h:
            h.write("\n".join(sorted(have | set(need))))
    return d


def proof_cache(commit, spec):
    """The proof cache of the BMB side at `commit`, every definition
    proved: built once. The cache is keyed by content, so the gate's cache
    of the port (`target/port-proof`) is a start where it exists; what it
    does not hold is proved here (from nothing the port takes about an
    hour in one process). Where the fixture is read by the compiler of its
    own commit (`use_compiler_of`) that start holds little: the queries of
    another compiler differ. There the definitions are dealt out to
    several processes first (`scripts/port_proof.py` of the compiler's
    repository), and the single run after it is the verdict as before."""
    d = twin_dir(commit, "bmb-cache")
    if not os.path.exists(os.path.join(d, ".done")):
        tree = commit_tree(commit, [spec["dir"]])
        src = os.path.join(tree, spec["dir"])
        files = sorted(os.path.join(src, f) for f in os.listdir(src) if f.endswith(".bmb"))
        seed = lang_bmb.path("target", "port-proof")
        dealt = lang_bmb.path("scripts", "port_proof.py")
        if _AT and os.path.exists(dealt):
            subprocess.run([sys.executable, dealt, "--bmb", _AT, d, *files], capture_output=True, text=True)
        elif os.path.isdir(seed) and not os.path.exists(d):
            shutil.copytree(seed, d)
        r = subprocess.run([proof_bin(), "verify", "--cache", d, *files], capture_output=True, text=True)
        bad = [ln for ln in r.stdout.splitlines() if '"status":"verified"' not in ln]
        if r.returncode != 0 or bad:
            raise RuntimeError(f"the port does not prove at {commit}: {bad[:5]}{r.stderr[-1000:]}")
        open(os.path.join(d, ".done"), "w").close()
    return d


def reference_bin(commit, spec):
    """The Rust side built at `commit` (release): the program whose output
    is the expected bytes of the corpus. The two sides print the same
    bytes there (the port's differential tests), so one reference serves
    both arms."""
    out = twin_dir(commit, "reference")
    exe = os.path.join(out, "release", spec["bin"])
    if not os.path.exists(exe):
        tree = commit_tree(commit, [spec["dir"], *spec.get("beside", [])])
        code, text = cargo(os.path.join(tree, spec["dir"]), out, ["build", "--release"])
        if code != 0:
            raise RuntimeError(f"the reference does not build at {commit}: {text[-2000:]}")
    return exe


def repo_cases(task, spec):
    """[(name, argv tail, expected stdout, expected exit code)] and the
    directory the cases run in. A case is a command line over files of
    the repository at the task's commit; its expected output is the
    reference's, computed once."""
    commit = task["commit"]
    cases = ([] if task.get("own_cases_only") else spec["corpus"]) + task.get("cases", [])
    if len({c["name"] for c in cases}) != len(cases):
        raise RuntimeError("two corpus cases have one name")
    tree = commit_tree(commit, sorted({f for c in cases for f in c.get("files", [])}))
    exe, out = None, []
    for c in cases:
        argv = c["args"] + c.get("files", [])
        f = twin_dir(commit, "expected", c["name"])
        if not os.path.exists(f + ".out"):
            exe = exe or reference_bin(commit, spec["rust"])
            os.makedirs(os.path.dirname(f), exist_ok=True)
            r = subprocess.run([exe, *argv], capture_output=True, cwd=tree, timeout=RUN_TIMEOUT)
            with open(f + ".code", "w") as h:
                h.write(str(r.returncode))
            with open(f + ".out", "wb") as h:
                h.write(r.stdout)
        with open(f + ".out", "rb") as a, open(f + ".code") as b:
            out.append((c["name"], argv, a.read(), int(b.read())))
    return out, tree


def run_repo_cases(exe, cases, cwd):
    passed, failures = 0, []
    for name, argv, want, code in cases:
        try:
            r = subprocess.run([exe, *argv], capture_output=True, timeout=RUN_TIMEOUT, cwd=cwd)
            ok = r.returncode == code and r.stdout == want
        except subprocess.TimeoutExpired:
            ok = False
        if ok:
            passed += 1
        else:
            failures.append(name)
    return passed, failures


def defs_of(task, arm, root):
    """{definition: text} of an arm's code, to see what a session changed.
    A repository fixture is split by function and method (`index.py`):
    its `impl` blocks are too large to be one item. The unlearned arm's
    are those of the Rust crate behind its surface."""
    if arm == "unlearned":
        import unlearned
        arm, root = "rust", unlearned.sync(root)
    if not repo_fixture(task["fixture"]):
        return bmb_defs(root) if arm == "bmb" else rust_defs(root)
    if arm == "bmb":
        return index.bmb_index(root, "src", rest=True)
    return index.rust_index(root, index.rust_files(os.path.join(root, "src")), src="src", rest=True)


def ws_files(ws):
    d = os.path.join(ws, "src")
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".bmb"))


# ---------- the BMB arm ----------

# The server's flags. `--write-tool` is the official write surface (ADR-0101).
# The port twin is measured with `--write-tool --compact` (ADR-0144;
# `PAIR_MCP` overrides): a `write` then returns the definitions that failed and a count of
# the proved ones, not one line per definition of the workspace.
def mcp_flags(fixture):
    if "PAIR_COND" in os.environ:
        return conditions()[os.environ["PAIR_COND"]]
    if "PAIR_MCP" in os.environ:
        return os.environ["PAIR_MCP"].split()
    # The port twin: the compact view (ADR-0144) and the window of a bounded
    # response, whose tool description names `query text` (ADR-0146).
    return ["--write-tool", "--compact", "--bounded"] if repo_fixture(fixture) else ["--write-tool"]


def parity_conditions():
    """The tool conditions of `parity.json`, as written there. `PAIR_COND`
    names the one a run is made under (`port`, `port-rename`,
    `port-rename-both`); it wins over `PAIR_MCP`."""
    with open(os.path.join(HERE, "parity.json"), encoding="utf-8") as h:
        out = json.load(h)["conditions"]
    cond = os.environ.get("PAIR_COND")
    if cond is not None and cond not in out:
        raise SystemExit(f"PAIR_COND={cond!r}: {', '.join(sorted(out))}")
    return out


def conditions():
    """{name: flags of the BMB arm's server} of the tool conditions."""
    return {name: c["flags"] for name, c in parity_conditions().items()}


def condition(fixture):
    """The name of the tool condition of a session on `fixture`: the one
    `PAIR_COND` names; without it the condition of `parity.json` that has
    exactly the server's flags and gives the Rust arm no tool of its own
    (flags say nothing about the Rust arm), or None (a fixture outside the
    port twin, or flags of no condition)."""
    if "PAIR_COND" in os.environ:
        parity_conditions()
        return os.environ["PAIR_COND"]
    flags = sorted(mcp_flags(fixture))
    return next((name for name, c in sorted(parity_conditions().items())
                 if sorted(c["flags"]) == flags and not c.get("rust")), None)


def rust_extra(fixture):
    """The names of the tools the condition of the run adds to the Rust
    arm (`rust` of the condition in `parity.json`): none without
    `PAIR_COND`."""
    if "PAIR_COND" not in os.environ:
        return []
    return list(parity_conditions()[os.environ["PAIR_COND"]].get("rust", []))


def rust_tools(extra=()):
    """The tools of the Rust arm with those a condition adds."""
    return RUST_TOOLS + [RUST_EXTRA[n] for n in extra]


def calls_of(calls, arm, fixture):
    """The scripted calls of `arm` in `calls` ({arm: calls} of a reference
    or a weak solution): those written for the tool condition of the run
    (`ARM:CONDITION`) where the task has them, else the arm's."""
    return calls.get(f"{arm}:{condition(fixture)}", calls[arm])


def stamp(task, arm):
    """The row fields that say under what a session ran: the documentation
    condition, for the BMB arm the server's flags, and the name of the tool
    condition of the run (in the rows of both arms: the Rust sessions of a
    run belong to its comparison, though no flag reaches them)."""
    fx = task["fixture"]
    out = {"docs": docs_of(fx), "mcp": " ".join(mcp_flags(fx)) if arm == "bmb" else None, "cond": condition(fx)}
    if arm == "rust" and "rename" in rust_extra(fx):
        out["rust_analyzer"] = language_server()  # the version the condition's `rename` ran with
    if arm == "unlearned":
        import unlearned
        out["table"] = unlearned.Table().digest  # the renaming the session saw
    return out


def make_tools(task, arm, root, target):
    """The tools of a session of `arm` on the code at `root`."""
    if arm == "bmb":
        return BmbTools(root, mcp_flags(task["fixture"]))
    if arm == "unlearned":
        import unlearned
        return unlearned.Tools(root, target)
    return RustTools(root, target, rust_extra(task["fixture"]))


class BmbTools:
    """`bmb mcp FLAGS DIR` (`mcp_flags`)."""

    def __init__(self, ws, flags=("--write-tool",)):
        self.p = subprocess.Popen([bmb_bin(), "mcp", *flags, ws], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True)
        self.next = 1
        self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "bmb-pair", "version": "1"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.p.stdin.flush()
        self.tools = [x for x in self.request("tools/list", {})["result"]["tools"] if x["name"] not in HIDDEN]

    def request(self, method, params):
        msg = {"jsonrpc": "2.0", "id": self.next, "method": method, "params": params}
        self.next += 1
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, name, args):
        if name not in {t["name"] for t in self.tools}:
            return f"unknown tool {name}", True
        r = self.request("tools/call", {"name": name, "arguments": args})["result"]
        return r["content"][0]["text"], r.get("isError", False)

    def close(self):
        self.p.stdin.close()
        self.p.wait()


# ---------- the Rust arm ----------

def _schema(props, required):
    return {"type": "object", "properties": props, "required": required}


RUST_TOOLS = [
    {"name": "list_dir", "description": "List a directory of the crate (directories end with /).",
     "inputSchema": _schema({"path": {"type": "string", "description": "relative to the crate root; default ."}}, [])},
    {"name": "read_file",
     "description": "Read a file, optionally a line range (1-based, inclusive). Lines are prefixed with their number and a tab.",
     "inputSchema": _schema({"path": {"type": "string"}, "start_line": {"type": "integer"},
                             "end_line": {"type": "integer"}}, ["path"])},
    {"name": "grep",
     "description": "Search files with a regular expression (Python re syntax), line by line. Output: `path:line:text` "
                    "for matches, `path-line-text` for context lines, `--` between separate groups. `path` is a file or "
                    "directory (recursive) or a list of them; default the whole crate.",
     "inputSchema": _schema({"pattern": {"type": "string"},
                             "path": {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]},
                             "context_before": {"type": "integer"}, "context_after": {"type": "integer"}},
                            ["pattern"])},
    {"name": "write_file", "description": "Create or replace a .rs file under src/ or tests/ with the given content.",
     "inputSchema": _schema({"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"])},
    {"name": "edit_file",
     "description": "Replace the one occurrence of `old` in a .rs file under src/ or tests/ with `new` (an error when "
                    "`old` occurs zero or several times).",
     "inputSchema": _schema({"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}},
                            ["path", "old", "new"])},
    {"name": "cargo_build", "description": "Run `cargo build --all-targets`. Returns the exit status and compiler output.",
     "inputSchema": _schema({}, [])},
    {"name": "cargo_test",
     "description": "Run `cargo test` (debug build), optionally only tests whose name contains FILTER. Returns the exit "
                    "status and output.",
     "inputSchema": _schema({"filter": {"type": "string"}}, [])},
]

# Tools only a tool condition gives the Rust arm (`rust` of the condition in
# `parity.json`).
#
# `rename`: the symbol is named by file, line and name. An agent has no
# cursor: `grep` and `read_file` print the file and the line number of every
# occurrence, and the harness finds the column (the first whole word NAME on
# the line), which a model counts badly. A path such as `module::Type::name`
# is no address the language server takes, and resolving one outside it
# would be a second, weaker resolver. Any occurrence will do, the
# declaration or a use.
RUST_EXTRA = {
    "rename": {
        "name": "rename",
        "description": "Rename a symbol (function, method, type, field, constant, variable) and every reference "
                       "to it in the crate, through the language server (rust-analyzer). Name the symbol by one "
                       "occurrence of it: the file, the line (1-based, as `grep` and `read_file` print it) and its "
                       "present name; the declaration or any use will do. Only .rs files under src/ and tests/ are "
                       "changed; the answer lists the places changed per file, and any place in another file that "
                       "the rename would have changed and did not. Does not build: run `cargo_build` afterwards.",
        "inputSchema": _schema({"path": {"type": "string"}, "line": {"type": "integer"},
                                "name": {"type": "string", "description": "the present name, as written on that line"},
                                "new_name": {"type": "string"}}, ["path", "line", "name", "new_name"]),
    },
}


def cargo(crate, target_dir, args, timeout=CARGO_TIMEOUT):
    env = {**os.environ, "CARGO_TARGET_DIR": target_dir, "CARGO_TERM_COLOR": "never", "RUST_BACKTRACE": "0",
           "CARGO_NET_OFFLINE": "true"}
    try:
        r = subprocess.run(["cargo", *args, "--offline"], cwd=crate, capture_output=True, text=True, env=env,
                           timeout=timeout)
        return r.returncode, r.stderr + r.stdout
    except subprocess.TimeoutExpired:
        return -1, f"timed out after {timeout} s"


def language_server():
    """The version of the rust-analyzer a condition with `rename` runs
    with; no run without it (and without the standard library's sources,
    which it reads to know the types of the crate's expressions)."""
    v = ra.version()
    if v is None:
        raise SystemExit("this tool condition gives the Rust arm `rename`, which needs rust-analyzer: "
                         "rustup component add rust-analyzer rust-src")
    sysroot = subprocess.run(["rustc", "--print", "sysroot"], capture_output=True, text=True).stdout.strip()
    if not os.path.isdir(os.path.join(sysroot, "lib", "rustlib", "src", "rust", "library")):
        raise SystemExit("this tool condition gives the Rust arm `rename`, which needs the standard library's "
                         "sources: rustup component add rust-src")
    return v


class RustTools:
    def __init__(self, crate, target_dir, extra=()):
        self.root = os.path.realpath(crate)
        self.target_dir = target_dir
        self.tools = rust_tools(extra)
        self.extra = set(extra)
        self.server = None
        self.renames = []
        if "rename" in self.extra:
            # Started with the session and gone with it: the crate loads
            # while the agent works, and a `rename` waits for it.
            self.version = language_server()
            self.server = ra.Server(self.root, target_dir + "-ra")

    def _path(self, p, write=False):
        if not isinstance(p, str) or os.path.isabs(p):
            raise ValueError(f"not a relative path: {p}")
        full = os.path.realpath(os.path.join(self.root, p or "."))
        if full != self.root and not full.startswith(self.root + os.sep):
            raise ValueError(f"path outside the crate: {p}")
        rel = os.path.relpath(full, self.root).split(os.sep)
        if rel[0] in ("target", ".git"):
            raise ValueError(f"not a crate file: {p}")
        if write and not (rel[0] in ("src", "tests") and full.endswith(".rs")):
            raise ValueError("only .rs files under src/ or tests/ may be written")
        return full

    def _files(self, p):
        full = self._path(p)
        if os.path.isfile(full):
            return [full]
        out = []
        for d, dirs, files in os.walk(full):
            dirs[:] = sorted(x for x in dirs if x != "target" and not x.startswith("."))
            out += [os.path.join(d, f) for f in sorted(files)]
        return sorted(out)

    def call(self, name, args):
        if name in RUST_EXTRA and name not in self.extra:
            return f"unknown tool {name}", True
        try:
            return getattr(self, "t_" + name)(**args)
        except Exception as e:  # noqa: BLE001 (any failure is the agent's error message)
            return f"error: {e}", True

    def _wrote(self, full):
        if self.server:
            self.server.changed(full)

    def facts(self):
        """What a result row says of the language server, beside its
        version (`stamp`): how long the crate took to load, and each
        rename's seconds (the first one's include what was left of the
        loading)."""
        if not self.server:
            return {}
        return {"ra_ready_s": self.server.ready_s, "rename_s": self.renames}

    def t_list_dir(self, path="."):
        full = self._path(path)
        return "".join(x + ("/" if os.path.isdir(os.path.join(full, x)) else "") + "\n"
                       for x in sorted(os.listdir(full)) if x not in ("target", ".git")), False

    def t_read_file(self, path, start_line=1, end_line=None):
        lines = open(self._path(path), encoding="utf-8", errors="replace").read().split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        end = len(lines) if end_line is None else min(end_line, len(lines))
        return "".join(f"{i}\t{lines[i - 1]}\n" for i in range(max(1, start_line), end + 1)), False

    def t_grep(self, pattern, path=".", context_before=0, context_after=0):
        rx = re.compile(pattern)
        paths = path if isinstance(path, list) else [path]
        out = []
        for f in sorted({f for p in paths for f in self._files(p)}):
            lines = open(f, encoding="utf-8", errors="replace").read().split("\n")
            if lines and lines[-1] == "":
                lines.pop()
            hits = [i for i, x in enumerate(lines) if rx.search(x)]
            if not hits:
                continue
            rel = os.path.relpath(f, self.root)
            shown, last = set(hits), None
            for i in hits:
                shown.update(range(max(0, i - context_before), min(len(lines), i + context_after + 1)))
            for j in sorted(shown):
                if last is not None and j != last + 1 and (context_before or context_after):
                    out.append("--")
                sep = ":" if j in hits else "-"
                out.append(f"{rel}{sep}{j + 1}{sep}{lines[j]}")
                last = j
        return ("\n".join(out) + "\n" if out else "(no matches)\n"), False

    def t_write_file(self, path, content):
        p = self._path(path, write=True)
        if not isinstance(content, str) or len(content.encode()) > WRITE_LIMIT:
            return f"error: content must be a string of at most {WRITE_LIMIT} bytes", True
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(content)
        self._wrote(p)
        return f"wrote {path} ({len(content.encode())} bytes)\n", False

    def t_edit_file(self, path, old, new):
        p = self._path(path, write=True)
        text = open(p, encoding="utf-8").read()
        n = text.count(old) if old else 0
        if n != 1:
            return f"error: `old` occurs {n} times in {path}", True
        with open(p, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new, 1))
        self._wrote(p)
        return f"edited {path}\n", False

    def t_rename(self, path, line, name, new_name):
        p = self._path(path, write=True)
        if not isinstance(new_name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", new_name) or new_name == "_":
            return f"error: not an identifier: {new_name!r}", True
        lines = open(p, encoding="utf-8").read().split("\n")
        if not isinstance(line, int) or not 1 <= line <= len(lines):
            return f"error: {path} has no line {line}", True
        col = ra.column(lines[line - 1], name) if isinstance(name, str) and name else None
        if col is None:
            return f"error: `{name}` is not on line {line} of {path}", True
        t0 = time.perf_counter()
        try:
            edits = self.server.rename(p, line - 1, col, new_name)
        except ra.Refused as e:
            self.renames.append(round(time.perf_counter() - t0, 3))
            why = "its file would move (a module); only text is changed" if "rename capability" in str(e) else e
            return f"error: rust-analyzer does not rename this: {why}", True
        done, left = [], []
        for f in sorted(edits):
            rel = os.path.relpath(os.path.realpath(f), self.root)
            try:
                full = self._path(rel, write=True)
            except ValueError:
                left.append((rel, len(edits[f])))
                continue
            with open(full, encoding="utf-8") as h:
                text = h.read()
            with open(full, "w", encoding="utf-8") as h:
                h.write(ra.apply_edits(text, edits[f]))
            self._wrote(full)
            done.append((rel, len(edits[f])))
        self.renames.append(round(time.perf_counter() - t0, 3))
        out = [f"renamed `{name}` to `{new_name}`: {sum(n for _, n in done)} places in {len(done)} files"]
        out += [f"{rel}: {n}" for rel, n in done]
        if left:
            out.append(f"NOT changed (only .rs files under src/ and tests/ are written): "
                       f"{sum(n for _, n in left)} places in {len(left)} files that also name it")
            out += [f"{rel}: {n}" for rel, n in left]
        return "\n".join(out) + "\n", bool(left)

    def _cargo(self, args):
        code, out = cargo(self.root, self.target_dir, args)
        if len(out) > OUTPUT_LIMIT:
            out = out[:OUTPUT_LIMIT] + f"\n... ({len(out) - OUTPUT_LIMIT} more characters)"
        return f"exit status: {code}\n{out}", code != 0

    def t_cargo_build(self):
        return self._cargo(["build", "--all-targets"])

    def t_cargo_test(self, filter=None):  # noqa: A002 (the tool's argument name)
        return self._cargo(["test"] + ([filter] if isinstance(filter, str) and filter else []))

    def close(self):
        if self.server:
            self.server.close()


# ---------- scope: which definitions changed ----------

def bmb_defs(ws):
    """{definition path: its normal-form text} of the workspace. The workspace
    holds normal form only (ADR-0019), so the text of a definition changes
    exactly when its own code does. Not the identity hash of `bmb hash`:
    that one names callees by their identities (ADR-0059 §1), so a changed
    callee changes every caller's identity too, which is not an edit of the
    caller."""
    out = {}
    for f in ws_files(ws):
        with open(f, encoding="utf-8") as h:
            text = h.read()
        m = re.search(r"^mod ([A-Za-z_][A-Za-z0-9_]*) \{$", text, re.M)
        unit = m.group(1) if m else os.path.basename(f)[:-4]
        out.update(split_items(text, unit, "    ", BMB_ITEM))
    return out


ITEM = r"(?:pub(?:\([a-z]+\))? )?(?:unsafe )?(fn|const|static|struct|enum|type|trait) ([A-Za-z_][A-Za-z0-9_]*)"
RUST_ITEM = re.compile("^" + ITEM)
BMB_ITEM = re.compile(r"^(?:spec )?(fn|const|struct|enum|type|trait) ([A-Za-z_][A-Za-z0-9_]*)")


def _item_end(lines, i):
    """The last line of the item that starts at line i: a `;` item or the
    line whose braces close the first `{` (strings and chars skipped)."""
    depth, opened = 0, False
    for j in range(i, len(lines)):
        s = re.sub(r'"(?:\\.|[^"\\])*"', '""', lines[j])
        s = re.sub(r"'(?:\\.|[^'\\])'", "''", s)
        s = s.split("//", 1)[0]
        for c in s:
            if c == "{":
                depth, opened = depth + 1, True
            elif c == "}":
                depth -= 1
        if opened and depth <= 0:
            return j
        if not opened and s.rstrip().endswith(";"):
            return j
    return len(lines) - 1


def split_items(text, module, indent, item):
    """{`module::name`: item text (with its doc and attribute lines)} of the
    items at `indent`, and `module::<rest>` for every other line. `impl`
    blocks are items named `module::impl HEAD`."""
    lines = text.split("\n")
    items, rest, i, docs = {}, [], 0, []
    while i < len(lines):
        ln = lines[i]
        body = ln[len(indent):] if ln.startswith(indent) and not ln.startswith(indent + " ") else None
        if body is not None and (body.startswith("///") or body.startswith("#[")):
            docs.append(ln)
            i += 1
            continue
        m = item.match(body) if body is not None else None
        head = None
        if m:
            head = m.group(2)
        elif body is not None and re.match(r"impl\b", body):
            head = body.rstrip(" {")
        if head is not None:
            end = _item_end(lines, i)
            items[f"{module}::{head}"] = "\n".join(docs + lines[i:end + 1])
            docs, i = [], end + 1
            continue
        rest += docs + [ln]
        docs = []
        i += 1
    items[f"{module}::<rest>"] = "\n".join(x for x in rest if x.strip())
    return items


def rust_items(text, module):
    """The top-level items of one Rust file (an approximation of BMB's
    definitions: macros, `mod` and `use` lines are the rest)."""
    return split_items(text, module, "", RUST_ITEM)


def rust_defs(crate):
    out = {}
    src = os.path.join(crate, "src")
    for d, dirs, files in os.walk(src):
        dirs.sort()
        for f in sorted(files):
            if f.endswith(".rs"):
                rel = os.path.relpath(os.path.join(d, f), src)[:-3].replace(os.sep, "::")
                with open(os.path.join(d, f), encoding="utf-8", errors="replace") as h:
                    # Judged without comments: BMB's normal form drops those an
                    # agent writes, so neither arm's scope counts them (ADR-0106).
                    out.update(rust_items(strip_comments(h.read(), inner=DOCS != "bare"), rel))
    return out


def changed(before, after):
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def out_of_scope(task, arm, before, after):
    sc = task.get("scope", {})
    if sc == "any":  # a replayed commit: what it takes is the session's to find
        return []
    allowed = set(sc.get(arm, []))
    new_ok = sc.get("new", False)
    return [k for k in changed(before, after)
            if k not in allowed and not (new_ok and k not in before)
            and not (k.endswith("::<rest>") and not after.get(k) and not before.get(k))]


# ---------- the hidden judge of a change ----------

def run_cases(exe, cases, cwd=None):
    passed, failures = 0, []
    for name, inp, want in cases:
        try:
            r = subprocess.run([exe], input=inp, capture_output=True, timeout=RUN_TIMEOUT, cwd=cwd)
            ok = r.returncode == 0 and r.stdout == want
        except subprocess.TimeoutExpired:
            ok = False
        if ok:
            passed += 1
        else:
            failures.append(name)
    return passed, failures


def judge_change(task, arm, root, before, work):
    t0 = time.perf_counter()
    if arm == "unlearned":
        # Judged as the Rust arm is, on the crate the surface maps back to.
        import unlearned
        arm, root = "rust", unlearned.sync(root)
    out = _judge_change(task, arm, root, before, work)
    out["judge_s"] = round(time.perf_counter() - t0, 3)  # what the hidden judge took (no part of `wall_s`)
    return out


def _judge_change(task, arm, root, before, work):
    out = {"built": False, "tests": None, "corpus_passed": 0, "corpus_total": 0, "corpus_failures": [],
           "out_of_scope": []}
    spec = repo_fixture(task["fixture"])
    cases, cwd = repo_cases(task, spec) if spec else (task_cases(task), None)
    out["corpus_total"] = len(cases)
    if arm == "bmb":
        exe = os.path.join(work, "judge-exe")
        cache = os.path.join(root, ".bmb-cache")
        r = subprocess.run([bmb_bin(), "build", *(["--cache", cache] if spec else []), *ws_files(root), "-o", exe],
                           capture_output=True, text=True)
        out["built"] = r.returncode == 0
    else:
        tgt = os.path.join(work, "judge-target")
        code, _ = cargo(root, tgt, ["build"])
        out["built"] = code == 0
        if out["built"]:
            code, _ = cargo(root, tgt, ["test"])
            out["tests"] = code == 0
        exe = os.path.join(tgt, "debug", spec["rust"]["bin"] if spec else task.get("rust_bin", task["fixture"]))
    after = defs_of(task, arm, root)
    if out["built"]:
        out["corpus_passed"], out["corpus_failures"] = (run_repo_cases(exe, cases, cwd) if spec
                                                        else run_cases(exe, cases))
    out["out_of_scope"] = out_of_scope(task, arm, before, after)
    out["changed"] = changed(before, after)
    # The change that was asked for took place: every
    # definition of `must_change` changed, appeared or went. Without it a
    # session that changes nothing passes the three checks above.
    out["not_done"] = sorted(set(task.get("must_change", {}).get(arm, [])) - set(out["changed"]))
    out["success"] = (out["built"] and out["tests"] is not False and out["corpus_passed"] == len(cases)
                      and not out["out_of_scope"] and not out["not_done"])
    return out


# ---------- agents ----------

class Scripted:
    """Replays [[tool, args], ..] one call per turn (the oracle and weak arms)."""

    def __init__(self, calls):
        self.calls = list(calls)
        self.usage = {"input_tokens": 0, "output_tokens": 0}

    def next_calls(self, last):
        if not self.calls:
            return []
        name, args = self.calls.pop(0)
        return [(name, args)]


def prompt(arm, task):
    with open(os.path.join(HERE, f"prompt-{arm}.md"), encoding="utf-8") as f:
        system = f.read()
    # A task of a twin whose two sides name things differently has one
    # prompt per arm (the same question in the arm's names).
    user = task["prompt"]
    return system, user[arm] if isinstance(user, dict) else user


def make_agent(kind, arm, task, script=None):
    if script is not None:
        return Scripted(script)
    if kind == "oracle":
        return Scripted(calls_of(task["oracle"], arm, task["fixture"]))
    from model_api import make_model_agent  # noqa: E402
    system, user = prompt(arm, task)
    if agent := make_model_agent(kind, system, user):
        return agent
    sys.exit(f"unknown agent {kind}")


# ---------- sessions ----------

def set_up(task, arm, dest, work):
    """The arm's starting copy with the task's `setup` applied: the tool
    calls that take the code back to the state the task starts from (a
    replayed commit undone). A BMB setup proves the
    workspace, so its result is kept per commit, task and condition."""
    if arm == "unlearned":
        # The Rust arm's start, beside the surface made of it (`unlearned.py`).
        import unlearned
        return unlearned.to_surface(set_up(task, "rust", unlearned.base_of(dest), work), dest)
    use_compiler_of(task)
    calls = task.get("setup", {}).get(arm)
    if not calls:
        return materialize(task, arm, dest)

    def apply(root):
        tools = (BmbTools(root, mcp_flags(task["fixture"])) if arm == "bmb"
                 else RustTools(root, os.path.join(work, "setup-target")))
        try:
            for name, args in calls:
                text, err = tools.call(name, args)
                if err:
                    raise RuntimeError(f"{task['id']} {arm}: setup call failed: {text[-2000:]}")
        finally:
            tools.close()

    if arm == "rust":
        materialize(task, arm, dest)
        apply(dest)
        return dest
    key = hashlib.sha256(json.dumps([docs_of(task["fixture"]), calls], sort_keys=True).encode()).hexdigest()[:16]
    kept = twin_dir(task["commit"], "setup", f"{task['id']}-{key}")
    if not os.path.exists(kept):
        tmp = os.path.join(work, "setup")
        materialize(task, arm, tmp)
        apply(tmp)
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        part = f"{kept}.{os.getpid()}"
        shutil.copytree(tmp, part, symlinks=True)
        if os.path.exists(kept):
            shutil.rmtree(part)
        else:
            os.replace(part, kept)
        shutil.rmtree(tmp)
    shutil.copytree(kept, dest, symlinks=True)
    return dest


# `PAIR_SESSIONS=DIR`: a record per session (`bench/m1/sessionlog.py`: every
# tool call with its arguments and the result text the model got, and each
# model request's stop reason, tokens and visible text) as
# `DIR/<task id>-<arm>[-stepK].json.gz`. Nothing of it is shown to the model
# and the rows are the same with or without it.
SESSIONS = os.environ.get("PAIR_SESSIONS")
SESSION_ID = None


def drive(agent, tools, comprehend):
    """One session: the agent's calls against `tools` until it stops or
    reaches the call limit. Returns the counts and the answer."""
    record = [] if SESSIONS and SESSION_ID else None
    if hasattr(agent, "set_tools"):
        agent.set_tools(tools.tools + ([harness.ANSWER_TOOL] if comprehend else []))
    m = {"tool_calls": 0, "resp_bytes": 0, "req_bytes": 0, "limit_hit": False, "calls_by_tool": {},
         "tool_errors": 0}
    answer, last = None, []
    t0 = time.perf_counter()
    while True:
        calls = agent.next_calls(last)
        if not calls:
            break
        last = []
        for name, args in calls:
            if m["tool_calls"] >= MAX_TOOL_CALLS:
                m["limit_hit"] = True
                break
            m["tool_calls"] += 1
            m["calls_by_tool"][name] = m["calls_by_tool"].get(name, 0) + 1
            m["req_bytes"] += len(json.dumps(args, ensure_ascii=False).encode())
            if name == "answer" and comprehend:
                answer = args.get("defs", [])
                text, err = '{"answered":true}', False
            else:
                text, err = tools.call(name, args)
                m["resp_bytes"] += len(text.encode())
            m["tool_errors"] += int(bool(err))
            last.append((name, args, text, err))
            if record is not None:
                record.append({"tool": name, "args": args, "result": text, "error": bool(err)})
        if m["limit_hit"]:
            break
    if record is not None:
        import sessionlog
        sessionlog.write(SESSIONS, {"id": SESSION_ID, "calls": record,
                                    "requests": list(getattr(agent, "requests", []))})
    return {**m, "tokens": math.ceil(m["resp_bytes"] / 4), "req_tokens": math.ceil(m["req_bytes"] / 4),
            "wall_s": round(time.perf_counter() - t0, 3), "model_usage": agent.usage,
            "stop": getattr(agent, "stop", None)}, answer


def run_task(task, arm, agent_kind, script=None):
    if "steps" in task:
        return run_history(task, arm, agent_kind, script)
    work = tempfile.mkdtemp(prefix=f"pair-{task['id']}-{arm}-")
    try:
        root = set_up(task, arm, os.path.join(work, "code"), work)
        before = defs_of(task, arm, root)
        tools = make_tools(task, arm, root, os.path.join(work, "target"))
        comprehend = task["kind"] == "comprehend"
        try:
            globals()["SESSION_ID"] = f"{task['id']}-{arm}"
            m, answer = drive(make_agent(agent_kind, arm, task, script), tools, comprehend)
        finally:
            tools.close()
        row = {"id": task["id"], "kind": task["kind"], "fixture": task["fixture"], "arm": arm, "agent": agent_kind,
               **stamp(task, arm), **m, **(tools.facts() if arm != "bmb" else {})}
        if comprehend:
            truth = task["truth"]
            want, got = set(truth[arm] if isinstance(truth, dict) else truth), set(answer or [])
            tp = len(want & got)
            row.update(precision=round(tp / len(got), 3) if got else (1.0 if not want else 0.0),
                       recall=round(tp / len(want), 3) if want else 1.0, answered=answer is not None)
            row["success"] = row["precision"] == 1.0 and row["recall"] == 1.0
        else:
            row.update(judge_change(task, arm, root, before, work))
        return row
    finally:
        shutil.rmtree(work, ignore_errors=True)


SUMS = ("tool_calls", "resp_bytes", "req_bytes", "tool_errors", "tokens", "req_tokens", "wall_s", "judge_s")


def run_history(task, arm, agent_kind, script=None):
    """A history task (ADR-0102, G5-L): the task's `steps` one after the
    other in one copy of the code, each a session of its own that finds
    the code as the one before left it. A step is judged when it ends, on
    its cases and those of the steps before; the row has the steps and
    their sums, and succeeds when the last step's judgement does.
    `script` is one list of calls per step."""
    work = tempfile.mkdtemp(prefix=f"pair-{task['id']}-{arm}-")
    try:
        root = set_up(task, arm, os.path.join(work, "code"), work)
        steps, cases = [], []
        for k, step in enumerate(task["steps"]):
            # Before the last step the fixture's corpus may still show what
            # later steps bring: a step is judged on the history's own cases.
            sub = {**task, "prompt": step["prompt"], "oracle": step["oracle"], "cases": cases + step["cases"],
                   "own_cases_only": k + 1 < len(task["steps"])}
            cases = sub["cases"]
            before = defs_of(task, arm, root)
            tools = make_tools(task, arm, root, os.path.join(work, "target"))
            try:
                globals()["SESSION_ID"] = f"{task['id']}-{arm}-step{k}"
                m, _ = drive(make_agent(agent_kind, arm, sub, None if script is None else script[k]), tools, False)
            finally:
                tools.close()
            steps.append({"step": k, **m, **(tools.facts() if arm != "bmb" else {}),
                          **judge_change(sub, arm, root, before, work)})
        usage = {}
        for st in steps:
            for key, v in st["model_usage"].items():
                if isinstance(v, (int, float)):
                    usage[key] = usage.get(key, 0) + v
        return {"id": task["id"], "kind": task["kind"], "fixture": task["fixture"], "arm": arm, "agent": agent_kind,
                **stamp(task, arm),
                **{key: round(sum(st[key] for st in steps), 3) for key in SUMS}, "model_usage": usage,
                "steps_passed": sum(1 for st in steps if st["success"]),
                **{key: steps[-1][key] for key in ("built", "tests", "corpus_passed", "corpus_total",
                                                   "corpus_failures", "success")},
                "steps": steps}
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------- tasks, check, run ----------

def load_tasks(d):
    """The tasks of directory `d`, with the solutions of its other tool
    conditions (`d/cond/CONDITION.json`: {task: {"oracle": {ARM:CONDITION:
    calls}, "weak": [the same per weak solution]}}; a set that is frozen
    gets a condition's solutions there, its task files stay as they are)."""
    out = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".json"):
            with open(os.path.join(d, f), encoding="utf-8") as h:
                out.append(json.load(h))
    cond = os.path.join(d, "cond")
    for f in sorted(os.listdir(cond)) if os.path.isdir(cond) else []:
        with open(os.path.join(cond, f), encoding="utf-8") as h:
            more = json.load(h)
        for t in out:
            m = more.get(t["id"])
            if m:
                t["oracle"] = {**t["oracle"], **m["oracle"]}
                t["weak"] = [{**w, **x} for w, x in zip(t["weak"], m["weak"], strict=True)]
    return out


def inner_doc(text):
    """A Rust module's inner doc `//!`, its lines joined by spaces."""
    lines = [ln[3:].strip() for ln in text.split("\n") if ln.startswith("//!")]
    return " ".join(x for x in lines if x)


def summaries(src):
    """{unit: `#[summary("..")]`} of a fixture's BMB files."""
    out = {}
    for f in sorted(os.listdir(src)):
        if f.endswith(".bmb"):
            with open(os.path.join(src, f), encoding="utf-8") as h:
                text = h.read()
            for m in re.finditer(r'#\[summary\("((?:\\.|[^"\\])*)"\)\]\s*mod ([A-Za-z_][A-Za-z0-9_]*)', text):
                out[m.group(2)] = m.group(1)
    return out


ITEM = re.compile(r"\s*(?:pub(?:\([a-z]+\))? )?(spec fn|proof fn|fn|struct|enum|trait|const)\s+([A-Za-z_][A-Za-z0-9_]*)")
EXTRA = re.compile(r"(?: (?:Requires|Ensures) [^.]*(?:\.(?! |$)[^.]*)*\.)*")


def item_docs(text):
    """{name: [doc, ..]} of a source text in either language: each run of
    `///` lines, joined by spaces, with the item that follows it (attribute
    lines between them skipped). A run before no item is under `?`."""
    out, run = {}, []
    for ln in text.split("\n"):
        t = ln.strip()
        if t.startswith("///") and not t.startswith("////"):
            run.append(t[3:].strip())
        elif run and (t.startswith(("#[", "//")) or not t):
            continue
        elif run:
            m = ITEM.match(ln)
            out.setdefault(m.group(2) if m else "?", []).append(" ".join(x for x in run if x))
            run = []
    if run:
        out.setdefault("?", []).append(" ".join(run))
    return out


def doc_parity(fixture):
    """The arms see the same documentation (ADR-0106 decision 1, ADR-0118):
    each Rust module's `//!` is its BMB unit's `#[summary]`, word for word;
    each definition's `///` in the BMB source is the `///` of the Rust item
    of the same name, which may go on only with `Requires ..` and
    `Ensures ..` sentences (what the BMB arm reads in the contract); a BMB
    definition summary is written as `///`, not on a `spec fn` or a
    `proof fn` (the Rust arm has no such item), and stays in the normal
    form as `#[summary]`."""
    rust = os.path.join(fixture_dir(fixture), "rust", "src")
    src = os.path.join(fixture_dir(fixture), "bmb")
    units = summaries(src)
    problems, total = [], 0
    for f in sorted(os.listdir(rust)):
        if not f.endswith(".rs"):
            continue
        with open(os.path.join(rust, f), encoding="utf-8") as h:
            rtext = h.read()
        doc = inner_doc(rtext)
        unit = f[:-3]
        want = units.get(unit)
        if doc != want:
            problems.append(f"{fixture}: {f}'s //! {doc!r} is not unit {unit}'s #[summary] {want!r}")
        b = os.path.join(src, unit + ".bmb")
        btext = ""
        if os.path.exists(b):
            with open(b, encoding="utf-8") as h:
                btext = h.read()
        bdocs, rdocs = item_docs(btext), item_docs(rtext)
        for name in sorted(set(bdocs) | set(rdocs)):
            bd, rd = bdocs.get(name, []), rdocs.get(name, [])
            if len(bd) != len(rd) or any(not r.startswith(x) or not EXTRA.fullmatch(r[len(x):]) for x, r in zip(bd, rd)):
                problems.append(f"{fixture}: {unit}::{name}: BMB /// {bd!r}, Rust /// {rd!r}")
        for ln in btext.split("\n"):
            if ln.startswith((" ", "\t")) and ln.strip().startswith("#[summary("):
                problems.append(f"{fixture}: {unit}.bmb writes a definition summary as an attribute: {ln.strip()[:60]}")
        total += sum(len(v) for v in bdocs.values())
        for m in re.finditer(r"///[^\n]*\n(?:\s*(?:///|#\[)[^\n]*\n)*\s*(spec fn|proof fn)\b", btext):
            problems.append(f"{fixture}: {unit}.bmb documents a {m.group(1)}")
    files = sorted(os.path.join(src, f) for f in os.listdir(src) if f.endswith(".bmb"))
    r = subprocess.run([bmb_bin(), "fmt", *files], capture_output=True, text=True)
    kept = sum(1 for ln in r.stdout.split("\n") if ln.startswith((" ", "\t")) and ln.strip().startswith("#[summary("))
    if r.returncode != 0 or kept != total:
        problems.append(f"{fixture}: {total} documented definitions in the BMB source, the normal form keeps {kept}")
    return problems


def check_twins(fixture):
    """Both programs of a fixture print every corpus case's expected bytes,
    and their documentation agrees (`doc_parity`)."""
    problems = doc_parity(fixture)
    work = tempfile.mkdtemp(prefix="pair-twin-")
    try:
        exe = os.path.join(work, "bmb-exe")
        src = os.path.join(fixture_dir(fixture), "bmb")
        cases = corpus(fixture)
        arms = []
        # Each arm in every documentation condition (ADR-0106, ADR-0118): a
        # stripped source is a measured one and must be the same program.
        for cond in ("summary", "none", "bare"):
            e = f"{exe}-{cond}"
            files = bmb_sources(src, os.path.join(work, f"bmb-{cond}"), cond)
            r = subprocess.run([bmb_bin(), "build", *files, "-o", e], capture_output=True, text=True)
            if r.returncode != 0:
                return [f"{fixture}: bmb build (docs {cond}) failed: {r.stdout[-2000:]}"]
            arms.append((f"bmb (docs {cond})", e))
        for cond in ("all", "summary", "none", "bare"):
            crate = os.path.join(work, f"crate-{cond}")
            shutil.copytree(os.path.join(fixture_dir(fixture), "rust"), crate, ignore=shutil.ignore_patterns("target"))
            strip_rust(crate, cond)
            tgt = os.path.join(work, f"target-{cond}")
            code, out = cargo(crate, tgt, ["build"])
            if code != 0:
                return [f"{fixture}: cargo build (docs {cond}) failed: {out[-2000:]}"]
            arms.append((f"rust (docs {cond})", os.path.join(tgt, "debug", fixture)))
        for arm, e in arms:
            n, fails = run_cases(e, cases)
            if fails:
                problems.append(f"{fixture}: {arm} differs from the corpus on {fails}")
        if not cases:
            problems.append(f"{fixture}: empty corpus")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return problems


WEAK_CHECKS = {
    "corpus": lambda r: r.get("built") and r["corpus_passed"] < r["corpus_total"],
    "scope": lambda r: bool(r.get("out_of_scope")),
    "done": lambda r: bool(r.get("not_done")),
    "build": lambda r: not r.get("built"),
    "answer": lambda r: not r["success"],
}


def prepare(tasks):
    """What is computed once per commit of a repository fixture and kept
    (the proof cache, the reference build, the expected outputs), made
    before sessions run side by side."""
    for t in tasks:
        spec = repo_fixture(t["fixture"])
        if not spec:
            continue
        use_compiler_of(t)
        proof_cache(t["commit"], spec["bmb"])
        if t["kind"] == "change":
            cases = [c for st in t.get("steps", [t]) for c in st.get("cases", [])]
            repo_cases({**t, "cases": cases}, spec)


def cmd_warm(a):
    """The proof cache of every commit the task sets name, one after
    another: from nothing a commit takes the cores of the machine for a
    quarter of an hour, which side by side with the other jobs of a check
    passes the limit of a job."""
    seen = set()
    for d in a.sets:
        for t in load_tasks(d):
            spec = repo_fixture(t["fixture"]) if t.get("commit") else None
            if spec and (t["fixture"], t["commit"]) not in seen:
                seen.add((t["fixture"], t["commit"]))
                use_compiler_of(t)
                proof_cache(t["commit"], spec["bmb"])
                print(f"warm: {t['fixture']} at {t['commit'][:12]}")


def cmd_check(a):
    import concurrent.futures
    import threading
    tasks = [t for t in load_tasks(a.tasks) if not a.only or t["id"] in a.only]
    problems = []
    for fx in sorted({t["fixture"] for t in tasks}):
        # A repository fixture's twins are compared by the port's own
        # differential tests (tests/port/cases.json).
        if not repo_fixture(fx):
            problems += check_twins(fx)
    lock = threading.Lock()
    # A check that was cut goes on from its log: a session whose row is
    # there (same task, arm and agent, and for the BMB arm the same tool
    # condition: a Rust session depends on it only where the condition
    # gives the Rust arm a tool) is not run again, its row is judged as it is.
    done = {}
    if a.log and os.path.exists(a.log):
        with open(a.log, encoding="utf-8") as h:
            for r in map(json.loads, h):
                done[(r["id"], r["arm"], r["agent"],
                      r.get("cond") if r["arm"] == "bmb" or "rust_analyzer" in r else None)] = r
    log = open(a.log, "a", encoding="utf-8") if a.log else None

    def problem(text):
        problems.append(text)
        print(text, file=sys.stderr, flush=True)

    def note(row):
        if log:
            with lock:
                log.write(json.dumps(row, ensure_ascii=False) + "\n")
                log.flush()

    def session(t, arm, agent, script=None):
        key = (t["id"], arm, agent, condition(t["fixture"]) if arm == "bmb" or rust_extra(t["fixture"]) else None)
        if key in done:
            return done[key]
        r = run_task(t, arm, agent, script)
        note(r)
        return r

    def one(unit):
        t, arm = unit
        r = session(t, arm, "oracle")
        if not r["success"]:
            problem(f"{t['id']} {arm}: oracle failed: {json.dumps(r, ensure_ascii=False)[:1500]}")
        for k, weak in enumerate(t.get("weak", [])):
            w = session(t, arm, f"weak{k}", calls_of(weak, arm, t["fixture"]))
            why = weak["fails"]
            if w["success"] or not WEAK_CHECKS[why](w):
                problem(f"{t['id']} {arm}: weak control {k} did not fail its {why} check: "
                        f"{json.dumps(w, ensure_ascii=False)[:1500]}")
        print(f"{t['id']} {arm}: oracle {'ok' if r['success'] else 'FAILED'}", file=sys.stderr, flush=True)

    units = [(t, arm) for t in tasks for arm in a.arms]
    if a.jobs > 1:
        # Sessions are independent (each has its own copy of the code);
        # what they share is made first.
        prepare(tasks)
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
            list(pool.map(one, units))
    else:
        for u in units:
            one(u)
    if problems:
        sys.exit(1)
    print(f"ok: {len(tasks)} tasks, {'both arms' if a.arms == ['bmb', 'rust'] else 'arms ' + ', '.join(a.arms)}")


def cmd_run(a):
    tasks = [t for t in load_tasks(a.tasks) if not a.only or t["id"] in a.only]
    # A run that was cut goes on where it stopped: a session whose row is
    # in `--out` is not run again (no session is retried, ADR-0021 §3).
    done = set()
    if a.out and os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as h:
            done = {(r["id"], r["arm"]) for r in map(json.loads, h)}
    out = open(a.out, "a", encoding="utf-8") if a.out else sys.stdout
    for t in tasks:
        for arm in a.arms:
            if (t["id"], arm) in done:
                continue
            r = run_task(t, arm, a.agent)
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            out.flush()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ck = sub.add_parser("check")
    ck.add_argument("--tasks", default=os.path.join(HERE, "tasks"))
    ck.add_argument("--only", nargs="*", help="only these tasks")
    ck.add_argument("--arms", nargs="+", default=["bmb", "rust"], choices=["bmb", "rust", "unlearned"])
    ck.add_argument("--jobs", type=int, default=1, help="sessions side by side (each builds: at most 2 on 4 cores)")
    ck.add_argument("--log", help="append every session's row (the oracle's and each weak control's) to this file; "
                                  "a session whose row is already there is not run again")
    wm = sub.add_parser("warm")
    wm.add_argument("sets", nargs="+", help="task directories")
    rn = sub.add_parser("run")
    rn.add_argument("--agent", default="oracle")
    rn.add_argument("--arms", nargs="+", default=["bmb", "rust"], choices=["bmb", "rust", "unlearned"])
    rn.add_argument("--tasks", default=os.path.join(HERE, "tasks"))
    rn.add_argument("--only", nargs="*")
    rn.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "warm":
        return cmd_warm(a)
    if "unlearned" in a.arms or os.path.realpath(a.tasks) == os.path.realpath(os.path.join(HERE, "unlearned", "tasks")):
        import unlearned
        if DOCS != unlearned.DOCS or "PAIR_DOCS" not in os.environ:
            raise SystemExit(f"the unlearned control and its task set are measured with PAIR_DOCS={unlearned.DOCS}, in every arm")
    {"check": cmd_check, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
