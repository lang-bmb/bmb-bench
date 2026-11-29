#!/usr/bin/env bash
# The small run before gate D's model runs: the unlearned control set (18
# tasks) in its three arms under the documentation condition bare, the
# reference model once, each task once and no retry. One arm per call, so
# that arms can run side by side; a run that was cut goes on from its rows.
#   run.sh ARM        (bmb, rust or unlearned)
# The gateway is named by BMB_GATEWAY; the compiler by BMB.
set -euo pipefail
cd "$(dirname "$0")/../../../.."
export PAIR_DOCS=bare
python3 bench/twin/pair.py run --agent anthropic:claude-sonnet-5-5 --tasks bench/twin/unlearned/tasks --arms "$1" \
    --out "bench/twin/results/3p-23-small/sonnet-1-$1.jsonl"
