#!/usr/bin/env bash
set -euo pipefail

# Run one storm-response eval variant: reset backend state -> generate traces -> grade.
#
# Usage:
#   ./scripts/run_local_eval.sh <variant-name> [--holdout] [--regrade]
#
# The agent configuration comes from the environment (defaults from .env):
#   ADS_PROMPT_STYLE         baseline | tuned
#   ADS_MODEL                agent model, e.g. gemini-3.8-flash
#   ADS_ROOT_THINKING_BUDGET coordinator thinking budget (0 = off)
#   ADS_JUDGE_MODEL          judge model for the LLM metrics
#
# Examples (the hill-climb rounds in docs/evaluation-report.md):
#   ADS_PROMPT_STYLE=baseline ./scripts/run_local_eval.sh r3-baseline
#   ADS_PROMPT_STYLE=tuned    ./scripts/run_local_eval.sh r3-tuned
#   ADS_PROMPT_STYLE=tuned ADS_ROOT_THINKING_BUDGET=1024 ./scripts/run_local_eval.sh r3-tuned-think
#   ADS_PROMPT_STYLE=tuned ./scripts/run_local_eval.sh r3-tuned --holdout
#   agents-cli eval compare artifacts/grade_results_r3-baseline/results_*.json \
#                           artifacts/grade_results_r3-tuned/results_*.json
#
# Outputs:
#   artifacts/traces_<variant>[_holdout]          (raw traces, git-ignored)
#   artifacts/grade_results_<variant>[_holdout]/  (results_<ts>.json + .html)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

VARIANT="${1:-}"
if [[ -z "${VARIANT}" || "${VARIANT}" == -* ]]; then
  echo "Usage: $0 <variant-name> [--holdout] [--regrade]" >&2
  exit 1
fi
shift

DATASET="tests/eval/datasets/storm-response-dataset.json"
SUFFIX=""
REGRADE_ONLY=false
for arg in "$@"; do
  case "$arg" in
    --holdout) DATASET="tests/eval/datasets/storm-response-holdout.json"; SUFFIX="_holdout" ;;
    --regrade) REGRADE_ONLY=true ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

# Snapshot caller-provided overrides, load .env defaults, then re-apply overrides.
OVERRIDES="$(env | grep -E '^ADS_(PROMPT_STYLE|MODEL|MODEL_LOCATION|ROOT_THINKING_BUDGET|JUDGE_MODEL|JUDGE_LOCATION)=' || true)"
if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi
while IFS= read -r line; do [[ -n "$line" ]] && export "${line?}"; done <<< "${OVERRIDES}"

if [[ -f ".venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

export NO_PROXY="${NO_PROXY:+${NO_PROXY},}127.0.0.1,localhost"
export no_proxy="${NO_PROXY}"

TRACES="artifacts/traces_${VARIANT}${SUFFIX}"
RESULTS="artifacts/grade_results_${VARIANT}${SUFFIX}"

# Each variant gets its own backend state so eval runs never touch the demo state
# in ads_backend_mcp/state/ and every run starts from the same baseline storm.
export ADS_STATE_DIR="${PROJECT_DIR}/artifacts/state_${VARIANT}${SUFFIX}"

echo "==> Variant:   ${VARIANT}${SUFFIX}"
echo "    Dataset:   ${DATASET}"
echo "    Agent:     ${ADS_MODEL:-gemini-3.8-flash}@${ADS_MODEL_LOCATION:-global} | prompt=${ADS_PROMPT_STYLE:-tuned} | root_thinking=${ADS_ROOT_THINKING_BUDGET:-0}"
echo "    Judge:     ${ADS_JUDGE_MODEL:-gemini-2.5-pro}"

if [[ "${REGRADE_ONLY}" != "true" ]]; then
  rm -rf "${ADS_STATE_DIR}"
  python3 -c "from ads_backend_mcp.store import ADSBackendStore; ADSBackendStore(state_dir='${ADS_STATE_DIR}').reset()"
  agents-cli eval generate \
    --dataset "${DATASET}" \
    --output "${TRACES}" \
    --concurrency 1
  # Re-run any case that failed on a 429 or malformed model response.
  python3 scripts/retry_failed_traces.py "${DATASET}" "${TRACES}" --attempts 3 || true
fi

agents-cli eval grade \
  --traces "${TRACES}" \
  --config tests/eval/eval_config.yaml \
  --output "${RESULTS}" \
  --qps "${ADS_EVAL_QPS:-0.1}"

echo ""
echo "Latest results: $(ls -t "${RESULTS}"/results_*.json | head -n 1)"
