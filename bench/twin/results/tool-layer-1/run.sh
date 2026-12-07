#!/usr/bin/env bash
# Tool layer, change 1 (README.md): five tasks, the BMB arm, with session
# records. BMB names the compiler under measurement, LANG_BMB the checkout the
# fixture is built from, BMB_GATEWAY the gateway. A run that was cut goes on
# from its rows.
set -uo pipefail
cd "$(dirname "$0")/../../../.."
D=bench/twin/results/tool-layer-1
export PAIR_COND=port-rename-both PAIR_SESSIONS=$D/sessions
python3 bench/twin/pair.py run --agent anthropic:claude-sonnet-5-5 --tasks bench/twin/gate-d --arms bmb \
    --only r15-swap-relevant_axioms r16-swap-oblige_given t01-replay-e1001 t03-replay-e0241 --out $D/bmb.jsonl
echo "part1 exit $?"
python3 bench/twin/pair.py run --agent anthropic:claude-sonnet-5-5 --tasks bench/twin/gate-d-h2 --arms bmb \
    --only h07-history-e0702 --out $D/bmb.jsonl
echo "exit $?"
