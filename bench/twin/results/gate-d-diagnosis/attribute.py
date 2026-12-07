#!/usr/bin/env python3
"""Where the input tokens of recorded sessions come from.
    attribute.py DIR ARM
The API counts a session's context again at every request. Each item that
enters the context (the opening prompt and tool list, a tool result, the
arguments of a call) is charged its size in tokens (bytes / 4) times the
number of requests that follow it. The position of a call among the requests
is taken in proportion (the records do not say which request made which
call), so the shares are estimates; the last line compares their sum with
the input the API counted. The output of a turn (its reasoning and the
arguments of its calls) is charged as the API counted it; the lines
"arguments" say how much of that is the text of the calls."""
import collections, glob, gzip, json, os, sys

def main(d, arm):
    written = collections.Counter(); cost = collections.Counter(); n_items = collections.Counter(); total_in = 0; reqs_all = 0
    for path in sorted(glob.glob(os.path.join(d, f"*-{arm}*.json.gz"))):
        r = json.load(gzip.open(path, "rt")); reqs = [q for q in r["requests"] if "input_tokens" in q]; calls = r["calls"]
        n = len(reqs); total_in += sum(q["input_tokens"] for q in reqs); reqs_all += n
        cost["opening prompt and tools"] += reqs[0]["input_tokens"] * n
        for i, c in enumerate(calls):
            at = min(n - 1, round((i + 1) * (n - 1) / max(1, len(calls))))   # the request that made the call
            later = n - 1 - at
            a = c["args"]
            if c["tool"] in ("query", "map"): kind = "result: " + a.get("name", "map")
            elif c["tool"] in ("write", "edit_file", "write_file"): kind = "result: write (failed)" if c["error"] else "result: write"
            else: kind = "result: " + c["tool"]
            cost[kind] += len(c["result"].encode()) // 4 * later; n_items[kind] += 1
            k2 = "arguments: write (failed)" if (c["tool"] in ("write", "edit_file") and c["error"]) else ("arguments: write" if c["tool"] in ("write", "edit_file", "write_file") else "arguments: read")
            n_items[k2] += 1; written[k2] += len(json.dumps(a, ensure_ascii=False).encode()) // 4 * later
        for j, q in enumerate(reqs):
            cost["output of earlier turns (reasoning and calls)"] += q["output_tokens"] * (n - 1 - j)
    s = sum(cost.values())
    for k, v in written.items(): print(f"  (of the output of earlier turns, {k}: {v:,}, {v / total_in:.1%})")
    print(f"{arm}: {reqs_all} requests, input counted by the API {total_in:,}, attributed {s:,} ({s / total_in:.2f})")
    for k, v in cost.most_common():
        print(f"  {v:>10,}  {v / total_in:5.1%}  {k}  ({n_items[k]} items)" if n_items[k] else f"  {v:>10,}  {v / total_in:5.1%}  {k}")

main(sys.argv[1], sys.argv[2])
