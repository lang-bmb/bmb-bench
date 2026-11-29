#!/usr/bin/env bash
# Gate D's task measure, the reference model, run N: the 72 tasks of the set
# gate-d in one arm, each task once and no retry. One arm per call, so that
# arms can run side by side; a run that was cut goes on from its rows.
#   run.sh N ARM              the judged condition (port-rename-both), every task
#   run.sh N ARM port         the control condition, the refactoring tasks only
# The gateway is named by BMB_GATEWAY; the compiler by BMB.
set -euo pipefail
cd "$(dirname "$0")/../../../.."
n=$1 arm=$2 cond=${3:-port-rename-both}
only=()
if [ "$cond" = port ]; then
    only=(--only $(cd bench/twin/gate-d && ls r*.json | sed 's/\.json$//'))
fi
PAIR_COND=$cond python3 bench/twin/pair.py run --agent anthropic:claude-sonnet-5-5 --tasks bench/twin/gate-d --arms "$arm" \
    "${only[@]}" --out "bench/twin/results/gate-d/sonnet-$n-$arm-$cond.jsonl"
