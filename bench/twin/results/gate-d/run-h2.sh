#!/usr/bin/env bash
# Gate D's task measure, the reference model, runs 2 and 3: the judged
# condition (port-rename-both) in one arm, each task once and no retry. The 64
# tasks that are not histories come from the set gate-d, the 8 histories from
# gate-d-h2 (the same tasks with complete statements); both go to one file.
# A run that was cut goes on from its rows.
#   run-h2.sh N ARM              every task: the 64, then the 8 histories
#   run-h2.sh N ARM LETTER..     only the tasks whose id starts with a letter
#                                given (c comprehension, r rename and swap,
#                                t replay, h history)
# The gateway is named by BMB_GATEWAY; the compiler by BMB.
set -euo pipefail
cd "$(dirname "$0")/../../../.."
n=$1 arm=$2
shift 2
letters="${*:-c r t h}"
out="bench/twin/results/gate-d/sonnet-$n-$arm-port-rename-both.jsonl"
ids() { (cd "bench/twin/$1" && ls ./*.json | sed 's/^\.\///; s/\.json$//' | grep -E "^[$2]" || true); }
for l in $letters; do
    set=gate-d
    [ "$l" = h ] && set=gate-d-h2
    only=($(ids "$set" "$l"))
    [ ${#only[@]} -gt 0 ] || continue
    PAIR_COND=port-rename-both python3 bench/twin/pair.py run --agent anthropic:claude-sonnet-5-5 \
        --tasks "bench/twin/$set" --arms "$arm" --only "${only[@]}" --out "$out"
done
