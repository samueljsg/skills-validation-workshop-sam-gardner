#!/usr/bin/env bash
set -euo pipefail

# Parameterized Agent Runtime deployment script.
# Loads GOOGLE_CLOUD_PROJECT and DEPLOY_REGION from .env (or existing env vars).
#
# Usage:
#   ./scripts/deploy.sh                  # Deploy using .env settings
#   ./scripts/deploy.sh --fresh          # Reset deployment_metadata.json first (use when switching GCP projects)
#   ./scripts/deploy.sh --status         # Check status of an in-progress async deployment
#   ./scripts/deploy.sh --no-wait        # Start deployment asynchronously

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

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
  echo "Resetting deployment_metadata.json for a fresh deployment to ${PROJECT_ID}..."
  printf '{\n  "remote_agent_runtime_id": null,\n  "deployment_timestamp": null\n}\n' > deployment_metadata.json
fi

echo "Deploying challenge-5-deployment to Agent Runtime..."
echo "  Project: ${PROJECT_ID}"
echo "  Region:  ${REGION}"

exec agents-cli deploy \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --no-confirm-project \
  "${EXTRA_ARGS[@]}"
