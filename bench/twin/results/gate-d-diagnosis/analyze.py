#!/usr/bin/env python3
"""Reads session records (PAIR_SESSIONS) and says where a session's tokens went.
    analyze.py DIR ARM
Per session: requests, the API's input and output tokens, calls by tool and
query form, write errors by diagnostic code, bounded-window probes, the
bytes written, and the bytes a write of only the changed lines would have sent
(line diff against the text of the same definition a query showed earlier;
a definition not shown before counts whole). The saving in tokens counts a
written byte once as output and once in the input of every later request."""
import collections, difflib, glob, gzip, json, os, re, sys

def chunks(code):
    """Top-level definitions of a written text: {name: text}."""
    out, cur, name = {}, [], None
    for line in code.split("\n"):
        m = re.match(r"(?:pub )?(?:proof |spec )?fn (\w+)", line)
        if m and (not cur or not all(l.startswith("#[") or not l.strip() for l in cur)):
            if name: out[name] = "\n".join(cur)
            cur, name = [], None
        if m and name is None: name = m.group(1)
        cur.append(line)
    if name: out[name] = "\n".join(cur)
    return out

def shown(results, name):
    """The latest text of fn `name` a query result showed."""
    for text in reversed(results):
        m = re.search(r"^(?:#\[[^\n]*\n)*(?:pub )?(?:proof |spec )?fn %s\(.*?^\}" % re.escape(name), text, re.S | re.M)
        if m: return m.group(0)
    return None

def main(d, arm):
    tot = collections.Counter(); forms = collections.Counter(); codes = collections.Counter(); tools = collections.Counter()
    rows = []
    for path in sorted(glob.glob(os.path.join(d, f"*-{arm}*.json.gz"))):
        r = json.load(gzip.open(path, "rt")); reqs = [q for q in r["requests"] if "input_tokens" in q]
        n = len(reqs); results = []; c = collections.Counter()
        # the request index after which each call's bytes sit in the context: approximate by call order
        calls = r["calls"]; per = max(1, n - 1)
        for i, call in enumerate(calls):
            tools[call["tool"]] += 1
            a = call["args"]; later = max(0, n - 1 - round(i * (n - 1) / max(1, len(calls))))
            if call["tool"] in ("query", "map"):
                forms[a.get("name", call["tool"])] += 1
                if '"truncated":true' in call["result"][:40]: c["probes"] += 1; c["probe_cost"] += reqs[min(n - 1, round(i * (n - 1) / max(1, len(calls))))]["input_tokens"]
                results.append(call["result"])
            elif call["tool"] in ("write", "edit_file", "write_file"):
                body = a.get("code") or a.get("diff") or a.get("new_text") or a.get("content") or ""
                sent = len(json.dumps(a, ensure_ascii=False).encode()); c["written"] += sent; c["writes"] += 1
                if call["error"]:
                    c["write_errors"] += 1
                    m = re.search(r'"code":"([EW]\d{4})"', call["result"]); codes[m.group(1) if m else call["result"][:30].strip()] += 1
                    c["error_bytes"] += sent
                if arm == "bmb" and a.get("code"):
                    need = 0
                    for name, text in chunks(a["code"]).items():
                        before = shown(results, name)
                        if before is None: need += len(text.encode()); c["defs_new_or_unseen"] += 1; continue
                        c["defs_rewritten"] += 1
                        diff = [l for l in difflib.ndiff(before.split("\n"), text.split("\n")) if l[:1] in "+-"]
                        need += sum(len(l.encode()) for l in diff) + 60
                    saved = max(0, len(a["code"].encode()) - need); c["could_save_bytes"] += saved
                    c["could_save_tokens"] += saved // 4 * (1 + later)
                    results.append(a["code"])
        c["requests"] = n; c["input"] = sum(q["input_tokens"] for q in reqs); c["output"] = sum(q["output_tokens"] for q in reqs)
        c["hidden"] = c["output"] - sum(q.get("visible_output_tokens", 0) for q in reqs)
        c["final_context"] = reqs[-1]["input_tokens"] if reqs else 0
        rows.append((os.path.basename(path).replace(".json.gz", ""), c)); tot.update(c)
    keys = ["requests", "input", "output", "hidden", "final_context", "writes", "write_errors", "written", "error_bytes", "defs_rewritten", "defs_new_or_unseen", "could_save_bytes", "could_save_tokens", "probes", "probe_cost"]
    print("session | " + " | ".join(keys))
    for name, c in rows + [("TOTAL", tot)]:
        print(name + " | " + " | ".join(str(c[k]) for k in keys))
    print("tools", dict(tools.most_common())); print("query forms", dict(forms.most_common())); print("write errors", dict(codes.most_common()))

main(sys.argv[1], sys.argv[2])
