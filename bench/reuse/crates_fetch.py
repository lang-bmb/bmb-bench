#!/usr/bin/env python3
"""The crates of the measure "The same form in real crates" (README.md):
which they are, by a rule, and how they are fetched. Standard library only.

    crates_fetch.py rank RANKDIR [PAGES]      copy the ranking of crates.io
    crates_fetch.py select RANKDIR OUT.json [N]   apply the rules, write the list
    crates_fetch.py fetch LIST.json DIR       download and unpack the listed crates

`rank` saves the answers of crates.io to "all crates, by downloads of the last
90 days" (`/api/v1/crates?sort=recent-downloads&per_page=100&page=K`) as they
came, with the time and their sha256 (RANKDIR/meta.json).

`select` walks that ranking from the top and takes the first N (20) crates
that pass every rule, in this order; nothing is picked or dropped by hand,
and every crate that fails is written down with the rule it failed:

1. The version is the one crates.io names as the crate's default (its highest
   version that is not yanked, a pre-release only when there is no other).
2. Its licence expression lets one use it under MIT or under Apache-2.0:
   an operand is `MIT` or `Apache-2.0` (a `WITH` exception makes it another
   licence); `OR` (or the old `/`) needs one such side, `AND` needs both.
3. Its `.crate` archive, from static.crates.io, has the sha256 crates.io
   gives for it, and unpacks as an archive of that crate (see `unpack`).
4. It is not a proc-macro crate (`[lib] proc-macro = true`).
5. Its build script does not generate source: there is no build script, or
   no `.rs` file under `src/` includes from `OUT_DIR` (`include!(.. "OUT_DIR"
   ..)` or `#[path = .. "OUT_DIR" ..]`). This is read from the text; a build
   script that only prints `cargo:` lines passes, and so does one that writes
   data the source reads with `include_bytes!`/`include_str!`.

`fetch` downloads the listed archives again, checks each sha256 against the
list, and unpacks each into its own new directory DIR/NAME; it prints the
`NAME=DIR/NAME/NAME-VERSION` arguments for `rs-canon rows`. DIR belongs
outside this repository: no crate source is kept here.

Archives are data from outside: they are unpacked with paths checked (no
absolute path, no `..`, no link, everything under NAME-VERSION/), and nothing
in them is ever run. At most one request a second goes to crates.io.
"""
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath

API = "https://crates.io/api/v1"
STATIC = "https://static.crates.io/crates"
AGENT = "rs-canon-measurement"
ALLOWED = ("mit", "apache-2.0")
MAX_UNPACKED = 1 << 30

INCLUDES = (
    re.compile(r'\binclude\s*!\s*[(\[{][^;]*?"OUT_DIR"'),
    re.compile(r'#\s*!?\s*\[\s*path\s*=[^\]]*?"OUT_DIR"'),
)


class Refused(Exception):
    """An input that is not what the rules take."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------- licence ----

def licence_ok(expr) -> bool:
    """The SPDX expression lets one use the crate under MIT or Apache-2.0."""
    if not expr:
        return False
    tokens = re.findall(r"\(|\)|/|[^\s()/]+", expr)
    pos = 0

    def peek():
        return tokens[pos].lower() if pos < len(tokens) else None

    def operand():
        nonlocal pos
        t = peek()
        if t is None or t in (")", "/", "or", "and", "with"):
            raise Refused(expr)
        pos += 1
        if t == "(":
            v = either()
            if peek() != ")":
                raise Refused(expr)
            pos += 1
            return v
        v = t in ALLOWED
        if peek() == "with":
            pos += 1
            if peek() in (None, "(", ")", "/", "or", "and", "with"):
                raise Refused(expr)
            pos += 1
            v = False
        return v

    def both():
        nonlocal pos
        v = operand()
        while peek() == "and":
            pos += 1
            v = operand() and v
        return v

    def either():
        nonlocal pos
        v = both()
        while peek() in ("or", "/"):
            pos += 1
            v = both() or v
        return v

    try:
        v = either()
    except Refused:
        return False
    return v and pos == len(tokens)


# ------------------------------------------------------------- archive ----

def unpack(data: bytes, name: str, version: str, dest: Path) -> Path:
    """Unpacks a `.crate` archive into `dest`, which must be empty or absent,
    and returns the crate's directory (dest/NAME-VERSION). Refuses an archive
    with an absolute path, a `..`, a member outside NAME-VERSION/, or anything
    but plain files and directories."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise Refused(f"{dest} is not empty")
    top = f"{name}-{version}"
    try:
        archive = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    except (tarfile.TarError, OSError, EOFError) as e:
        raise Refused(f"not a gzip tar archive: {e}")
    with archive:
        try:
            members = archive.getmembers()
        except (tarfile.TarError, OSError, EOFError) as e:
            raise Refused(f"not a gzip tar archive: {e}")
        total = 0
        for m in members:
            path = PurePosixPath(m.name)
            if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != top or "\\" in m.name:
                raise Refused(f"member outside {top}/: {m.name!r}")
            if not (m.isfile() or m.isdir()):
                raise Refused(f"member that is not a file or a directory: {m.name!r}")
            total += m.size
            if total > MAX_UNPACKED:
                raise Refused("the archive unpacks to more than 1 GiB")
        dest.mkdir(parents=True, exist_ok=True)
        try:
            archive.extractall(dest, members=members, filter="data")
        except (tarfile.TarError, OSError) as e:
            raise Refused(f"the archive does not unpack: {e}")
    root = dest / top
    if not root.is_dir():
        raise Refused(f"no {top}/ in the archive")
    return root


def source_files(root: Path):
    """The `.rs` files under root/src, sorted; links are not followed."""
    out = []
    for d, dirs, files in os.walk(root / "src", followlinks=False):
        dirs.sort()
        for f in sorted(files):
            p = Path(d) / f
            if f.endswith(".rs") and p.is_file() and not p.is_symlink():
                out.append(p)
    return out


def inspect(root: Path):
    """Rules 4 and 5 on an unpacked crate: (the reason it fails or None, a
    note on its build script)."""
    try:
        manifest = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return f"Cargo.toml does not parse: {e}", ""
    lib = manifest.get("lib")
    if isinstance(lib, dict) and (lib.get("proc-macro") is True or lib.get("proc_macro") is True):
        return "a proc-macro crate", ""
    package = manifest.get("package")
    build = package.get("build") if isinstance(package, dict) else None
    if build is False:
        return None, "no build script"
    rel = build if isinstance(build, str) else "build.rs"
    script = root / rel
    if ".." in PurePosixPath(rel).parts or PurePosixPath(rel).is_absolute() or script.is_symlink() or not script.is_file():
        return None, "no build script"
    for f in source_files(root):
        text = f.read_text(encoding="utf-8", errors="replace")
        if any(p.search(text) for p in INCLUDES):
            return f"the build script generates source ({f.relative_to(root).as_posix()} includes from OUT_DIR)", ""
    names = "OUT_DIR" in script.read_text(encoding="utf-8", errors="replace")
    return None, f"build script {rel}: " + ("names OUT_DIR; no source file includes from it" if names else "does not name OUT_DIR")


# ----------------------------------------------------------- selection ----

def select(ranking, n, version_of, archive_of, work: Path):
    """Walks `ranking` (entries with rank, name, recent_downloads, version)
    and returns (the first n that pass, the rejected with reasons, how many
    entries were examined). `version_of(name, version)` gives crates.io's
    record of the version, `archive_of(name, version)` the archive's bytes."""
    chosen, rejected, examined = [], [], 0
    for entry in ranking:
        if len(chosen) == n:
            break
        examined += 1
        name, version = entry["name"], entry.get("version")

        def reject(reason, **more):
            rejected.append({"rank": entry["rank"], "name": name, "version": version, "reason": reason, **more})

        if not version:
            reject("no version that is not yanked")
            continue
        record = version_of(name, version)
        if record.get("yanked"):
            reject("no version that is not yanked")
            continue
        licence = record.get("license")
        if not licence_ok(licence):
            reject(f"licence: {licence}")
            continue
        data = archive_of(name, version)
        digest = sha256(data)
        if digest != record.get("checksum"):
            reject("the archive's sha256 is not the checksum crates.io gives", sha256=digest)
            continue
        try:
            root = unpack(data, name, version, Path(work) / f"{entry['rank']}-{name}")
        except Refused as e:
            reject(f"the archive is refused: {e}", sha256=digest)
            continue
        reason, note = inspect(root)
        if reason:
            reject(reason, licence=licence, sha256=digest)
            continue
        chosen.append({"rank": entry["rank"], "name": name, "version": version,
                       "recent_downloads": entry["recent_downloads"], "licence": licence, "sha256": digest,
                       "crates_io_checksum": record["checksum"], "size": len(data), "build_script": note})
    if len(chosen) < n:
        raise Refused(f"the ranking ended after {examined} crates with {len(chosen)} of {n} selected: copy more pages")
    return chosen, rejected, examined


# ------------------------------------------------------------- network ----

_last = [0.0]


def get(url: str) -> bytes:
    """One GET, at most one a second, as a client that names only the tool."""
    wait = _last[0] + 1.05 - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.URLError as e:
        raise Refused(f"{url}: {e}")
    finally:
        _last[0] = time.monotonic()


def version_of(name, version):
    return json.loads(get(f"{API}/crates/{name}/{version}"))["version"]


def archive_of(name, version):
    return get(f"{STATIC}/{name}/{name}-{version}.crate")


def rank(out: Path, pages: int) -> int:
    out.mkdir(parents=True, exist_ok=True)
    meta = {"source": f"{API}/crates?sort=recent-downloads&per_page=100&page=K", "pages": []}
    for k in range(1, pages + 1):
        url = f"{API}/crates?sort=recent-downloads&per_page=100&page={k}"
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        data = get(url)
        (out / f"page-{k}.json").write_bytes(data)
        meta["pages"].append({"page": k, "url": url, "taken_at": at, "sha256": sha256(data), "file": f"page-{k}.json"})
        print(f"page {k}: {len(json.loads(data)['crates'])} crates, sha256 {sha256(data)}")
    (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return 0


def read_ranking(rankdir: Path):
    meta = json.loads((rankdir / "meta.json").read_text(encoding="utf-8"))
    ranking = []
    for page in meta["pages"]:
        data = (rankdir / page["file"]).read_bytes()
        if sha256(data) != page["sha256"]:
            raise Refused(f"{page['file']} is not the copy meta.json records")
        for c in json.loads(data)["crates"]:
            version = c.get("default_version") or c.get("max_stable_version") or c.get("max_version")
            ranking.append({"rank": len(ranking) + 1, "name": c["name"], "recent_downloads": c["recent_downloads"],
                            "version": None if c.get("yanked") else version})
    return meta, ranking


def select_command(rankdir: Path, out: Path, n: int) -> int:
    meta, ranking = read_ranking(rankdir)
    with tempfile.TemporaryDirectory(prefix="crates-select-") as work:
        chosen, rejected, examined = select(ranking, n, version_of, archive_of, Path(work))
    reasons = {}
    for r in rejected:
        key = r["reason"].split(":")[0].split(" (")[0]
        reasons[key] = reasons.get(key, 0) + 1
    result = {
        "what": "The crates of the measure of the same form in real crates: the ranking as copied, the crates selected by the rules of crates_fetch.py, and the crates rejected with the rule each failed.",
        "ranking_source": meta["source"],
        "ranking_pages": [{k: p[k] for k in ("page", "url", "taken_at", "sha256")} for p in meta["pages"]],
        "selected_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "wanted": n,
        "examined": examined,
        "rejected_by_reason": dict(sorted(reasons.items())),
        "selected": chosen,
        "rejected": rejected,
        "ranking": ranking[:examined],
    }
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    for c in chosen:
        print(f"{c['rank']:3} {c['name']} {c['version']}  {c['licence']}  [{c['build_script']}]")
    print(f"examined {examined}, selected {len(chosen)}, rejected {len(rejected)}: {result['rejected_by_reason']}")
    return 0


def fetch(listing: Path, dest: Path) -> int:
    chosen = json.loads(listing.read_text(encoding="utf-8"))["selected"]
    dest.mkdir(parents=True, exist_ok=True)
    lines = []
    for c in chosen:
        data = archive_of(c["name"], c["version"])
        if sha256(data) != c["sha256"]:
            raise Refused(f"{c['name']} {c['version']}: the archive's sha256 is {sha256(data)}, the list has {c['sha256']}")
        root = unpack(data, c["name"], c["version"], dest / c["name"])
        lines.append(f"{c['name']}={root}")
    print("\n".join(lines))
    return 0


def main(argv):
    try:
        if len(argv) in (3, 4) and argv[1] == "rank":
            return rank(Path(argv[2]), int(argv[3]) if len(argv) == 4 else 1)
        if len(argv) in (4, 5) and argv[1] == "select":
            return select_command(Path(argv[2]), Path(argv[3]), int(argv[4]) if len(argv) == 5 else 20)
        if len(argv) == 4 and argv[1] == "fetch":
            return fetch(Path(argv[2]), Path(argv[3]).resolve())
    except Refused as e:
        sys.exit(f"crates_fetch: {e}")
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
