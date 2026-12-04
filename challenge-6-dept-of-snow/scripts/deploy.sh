#!/usr/bin/env bash
set -euo pipefail

# Deploy challenge-6-dept-of-snow to Agent Runtime.
#
# Usage:
#   ./scripts/deploy.sh
#   ./scripts/deploy.sh --fresh
#   ./scripts/deploy.sh --status
#   ./scripts/deploy.sh --no-wait

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

# Caller-provided ADS_* settings win over .env defaults.
OVERRIDES="$(env | grep -E '^ADS_(MODEL|MODEL_LOCATION|PROMPT_STYLE|ROOT_THINKING_BUDGET)=' || true)"
if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi
while IFS= read -r line; do [[ -n "$line" ]] && export "${line?}"; done <<< "${OVERRIDES}"

FRESH=false
EXTRA_ARGS=()
for arg in "$@"; do
  if [[ "$arg" == "--fresh" ]]; then
    FRESH=true
  else
    EXTRA_ARGS+=("$arg")
  fi
done

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
REGION="${DEPLOY_REGION:-us-central1}"

if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "your-gcp-project-id" ]]; then
  echo "ERROR: GOOGLE_CLOUD_PROJECT is not set. Update .env or export GOOGLE_CLOUD_PROJECT." >&2
  exit 1
fi

if [[ "${FRESH}" == "true" ]]; then
  printf '{\n  "remote_agent_runtime_id": null,\n  "deployment_timestamp": null\n}\n' > deployment_metadata.json
fi

echo "Deploying challenge-6-dept-of-snow to Agent Runtime..."
echo "  Project: ${PROJECT_ID}"
echo "  Region:  ${REGION}"

# The deployed container does not get .env, so pass the agent settings explicitly.
# Override per deploy, e.g. ADS_MODEL=gemini-2.5-flash-lite ADS_MODEL_LOCATION=us-central1 ./scripts/deploy.sh
ENV_VARS="ADS_MODEL=${ADS_MODEL:-gemini-3.8-flash},ADS_MODEL_LOCATION=${ADS_MODEL_LOCATION:-global}"
ENV_VARS+=",ADS_PROMPT_STYLE=${ADS_PROMPT_STYLE:-tuned},ADS_ROOT_THINKING_BUDGET=${ADS_ROOT_THINKING_BUDGET:-0}"
if [[ -n "${DISCOVERY_ENGINE_DATASTORE_FULL_NAME:-}" ]]; then
  ENV_VARS+=",DISCOVERY_ENGINE_DATASTORE_FULL_NAME=${DISCOVERY_ENGINE_DATASTORE_FULL_NAME}"
fi
echo "  Agent:   ${ADS_MODEL:-gemini-3.8-flash}@${ADS_MODEL_LOCATION:-global} (prompt=${ADS_PROMPT_STYLE:-tuned})"

exec agents-cli deploy \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --no-confirm-project \
  --update-env-vars "${ENV_VARS}" \
  "${EXTRA_ARGS[@]}"
