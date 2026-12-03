#!/usr/bin/env bash
set -euo pipefail

# Runs the full local Challenge 4 hill-climbing loop:
#   1) Baseline (simple prompt) -> generate + grade
#   2) Improved (detailed prompt) -> generate + grade
#   3) Compare baseline vs. improved results
#
# Usage:
#   ./scripts/run_local_eval.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

if [[ -f ".venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

# Ensure local ADK eval server traffic on 127.0.0.1/localhost bypasses any HTTP proxy.
export NO_PROXY="${NO_PROXY:+${NO_PROXY},}127.0.0.1,localhost"
export no_proxy="${NO_PROXY}"

echo "==> Step 1/3: Baseline run (GARDNER_PROMPT_STYLE=simple)"
export GARDNER_PROMPT_STYLE=simple
agents-cli eval generate \
  --dataset tests/eval/datasets/basic-dataset.json \
  --output artifacts/traces_simple \
  --concurrency 2

agents-cli eval grade \
  --traces artifacts/traces_simple \
  --config tests/eval/eval_config.yaml \
  --output artifacts/grade_results_simple \
  --qps 0.4

echo ""
echo "==> Step 2/3: Improved run (GARDNER_PROMPT_STYLE=detailed)"
export GARDNER_PROMPT_STYLE=detailed
agents-cli eval generate \
  --dataset tests/eval/datasets/basic-dataset.json \
  --output artifacts/traces_detailed \
  --concurrency 2

agents-cli eval grade \
  --traces artifacts/traces_detailed \
  --config tests/eval/eval_config.yaml \
  --output artifacts/grade_results_detailed \
  --qps 0.4

BASELINE_JSON="$(ls -t artifacts/grade_results_simple/results_*.json | head -n 1)"
DETAILED_JSON="$(ls -t artifacts/grade_results_detailed/results_*.json | head -n 1)"

echo ""
echo "==> Step 3/3: Comparing baseline vs. improved results"
echo "    Baseline: ${BASELINE_JSON}"
echo "    Improved: ${DETAILED_JSON}"
agents-cli eval compare "${BASELINE_JSON}" "${DETAILED_JSON}"
