#!/usr/bin/env python3
"""Carry a long run across stops, kills and restarts of the machine.

A registered run of `real.py` takes days of machine time; the container it
runs in can be restarted, which kills every process. This keeps the run's
steps (`real.py defs`, then the `real.py run` commands) going and writes down
every start and every continuation, as the registration requires (section 7:
"the machine of every start of the run, its load, and every continuation").

    carry.py start DIR SPEC.json   copy the spec to DIR and start its steps
    carry.py ensure DIR            start them again if they are not running and
                                   not finished, stopped or failing (idempotent;
                                   run it after a restart, and on a schedule)
    carry.py stop DIR              stop between two rows (W/STOP of every step,
                                   real.py exits 75) and wait
    carry.py resume DIR            undo `stop` (or clear the failure count) and ensure
    carry.py status DIR

SPEC.json is {"steps": [[argv..], ..], "env": {..}}. Each step must continue
where it stopped when started again (`real.py defs` and `real.py run` do: they
skip what their output file has). A step that exits 0 is done and is not run
again; 75 is a stop between rows; any other exit is a failure, and after three
failures of the same step in a row `ensure` leaves it to a person.

DIR/carry.jsonl gets one line per event: `start`, `continued` (with the
previous event, so a continuation after a kill is told from one after a stop),
`step_done`, `stopped`, `failed`, `finished`. Every line has the time, the
machine's boot id (a new one means the machine was restarted) and the 1-minute
load. Standard library only.
"""
import json
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STOPPED = 75
MAX_FAILURES = 3


def boot_id():
    try:
        return open("/proc/sys/kernel/random/boot_id", encoding="utf-8").read().strip()
    except OSError:
        return None


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(d, event, **kw):
    with open(os.path.join(d, "carry.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"event": event, "time": now(), "boot_id": boot_id(),
                            "load": os.getloadavg()[0], **kw}) + "\n")
        f.flush()
        os.fsync(f.fileno())


def events(d):
    p = os.path.join(d, "carry.jsonl")
    if not os.path.exists(p):
        return []
    out = []
    for line in open(p, encoding="utf-8").read().splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            break
    return out


def spec(d):
    return json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))


def works(sp):
    """The --work directories of the steps (where real.py looks for STOP)."""
    out = []
    for argv in sp["steps"]:
        if "--work" in argv:
            out.append(argv[argv.index("--work") + 1])
    return out


def outputs(sp):
    out = []
    for argv in sp["steps"]:
        if "--out" in argv:
            out.append(argv[argv.index("--out") + 1])
    return out


def lines(path):
    if not os.path.exists(path):
        return 0
    return sum(1 for x in open(path, encoding="utf-8", errors="replace") if x.strip())


def alive(d):
    """The pid of the running carrier of DIR, or None. A pid file left from
    before a restart can name another process: the command line must be ours."""
    p = os.path.join(d, "pid")
    if not os.path.exists(p):
        return None
    try:
        pid = int(open(p, encoding="utf-8").read().strip())
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
    except (ValueError, OSError):
        return None
    if b"_carry" in cmd and os.path.abspath(d).encode() in cmd:
        return pid
    return None


def state(d):
    ev = events(d)
    if any(e["event"] == "finished" for e in ev):
        return "finished"
    if os.path.exists(os.path.join(d, "STOP")):
        return "stopped"
    if alive(d):
        return "running"
    fails = 0
    for e in reversed(ev):
        if e["event"] == "failed":
            fails += 1
        elif e["event"] in ("step_done", "resumed"):
            break
    if fails >= MAX_FAILURES:
        return "failing"
    return "not running"


def launch(d):
    """The carrier, detached from this shell (its own session), so that the
    shell or the agent that started it can end."""
    logf = open(os.path.join(d, "log.txt"), "a")
    p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "_carry", os.path.abspath(d)],
                         stdout=logf, stderr=logf, stdin=subprocess.DEVNULL, start_new_session=True)
    with open(os.path.join(d, "pid"), "w", encoding="utf-8") as f:
        f.write(f"{p.pid}\n")
    return p.pid


def carry(d):
    """The carrier itself: the steps in order, each skipped when done."""
    sp = spec(d)
    env = dict(os.environ, **sp.get("env", {}))
    for i, argv in enumerate(sp["steps"]):
        if os.path.exists(os.path.join(d, f"done.{i}")):
            continue
        log(d, "step_start", step=i, rows=[lines(o) for o in outputs(sp)])
        r = subprocess.run(argv, env=env)
        if r.returncode == 0:
            open(os.path.join(d, f"done.{i}"), "w").close()
            log(d, "step_done", step=i, rows=[lines(o) for o in outputs(sp)])
        elif r.returncode == STOPPED:
            log(d, "stopped", step=i, rows=[lines(o) for o in outputs(sp)])
            return
        else:
            log(d, "failed", step=i, exit=r.returncode, rows=[lines(o) for o in outputs(sp)])
            return
    log(d, "finished", rows=[lines(o) for o in outputs(sp)])


def start(d, spec_path):
    os.makedirs(d, exist_ok=True)
    if os.path.exists(os.path.join(d, "spec.json")):
        sys.exit(f"carry: {d} has a spec already; use ensure")
    sp = json.load(open(spec_path, encoding="utf-8"))
    with open(os.path.join(d, "spec.json"), "w", encoding="utf-8") as f:
        json.dump(sp, f, indent=1)
    pid = launch(d)
    log(d, "start", pid=pid)
    print(f"carry: started ({pid})")


def ensure(d):
    st = state(d)
    if st != "not running":
        print(f"carry: {st}")
        return 0 if st != "failing" else 1
    ev = events(d)
    prev = ev[-1] if ev else None
    pid = launch(d)
    log(d, "continued", pid=pid, previous=prev,
        restarted=prev is not None and prev.get("boot_id") != boot_id(),
        rows=[lines(o) for o in outputs(spec(d))])
    print(f"carry: continued ({pid}); previous event {prev and prev['event']}")
    return 0


def stop(d, wait=True):
    open(os.path.join(d, "STOP"), "w").close()
    for w in works(spec(d)):
        os.makedirs(w, exist_ok=True)
        open(os.path.join(w, "STOP"), "w").close()
    while wait and alive(d):
        time.sleep(5)
    print("carry: stopped")


def resume(d):
    for p in [os.path.join(d, "STOP")] + [os.path.join(w, "STOP") for w in works(spec(d))]:
        if os.path.exists(p):
            os.remove(p)
    log(d, "resumed")
    return ensure(d)


def status(d):
    ev = events(d)
    print(f"carry: {state(d)}; {len(ev)} events; last: {json.dumps(ev[-1]) if ev else None}")
    for o in outputs(spec(d)):
        print(f"  {o}: {lines(o)} lines")


def main(argv):
    if len(argv) >= 2 and argv[0] == "_carry":
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        carry(argv[1])
        return 0
    if len(argv) == 3 and argv[0] == "start":
        start(argv[1], argv[2])
        return 0
    if len(argv) == 2 and argv[0] in ("ensure", "stop", "resume", "status"):
        return {"ensure": ensure, "stop": stop, "resume": resume, "status": status}[argv[0]](argv[1]) or 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
