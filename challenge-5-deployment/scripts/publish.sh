#!/usr/bin/env bash
set -euo pipefail

# Parameterized Gemini Enterprise registration script.
# Reads GOOGLE_CLOUD_PROJECT, GEMINI_ENTERPRISE_APP_ID, GEMINI_DISPLAY_NAME,
# and GEMINI_DESCRIPTION from .env (or existing env vars), and auto-detects
# remote_agent_runtime_id from deployment_metadata.json.
#
# Usage:
#   ./scripts/publish.sh --list          # List Gemini Enterprise apps in GOOGLE_CLOUD_PROJECT
#   ./scripts/publish.sh                 # Register deployed agent using .env settings
#   ./scripts/publish.sh --interactive   # Interactive registration prompt

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "your-gcp-project-id" ]]; then
  echo "ERROR: GOOGLE_CLOUD_PROJECT is not set. Update .env or export GOOGLE_CLOUD_PROJECT." >&2
  exit 1
fi

for arg in "$@"; do
  if [[ "$arg" == "--list" ]]; then
    exec agents-cli publish gemini-enterprise --project-id "${PROJECT_ID}" --list
  fi
  if [[ "$arg" == "--interactive" || "$arg" == "-i" ]]; then
    exec agents-cli publish gemini-enterprise --project-id "${PROJECT_ID}" --interactive
  fi
done

APP_ID="${GEMINI_ENTERPRISE_APP_ID:-}"
DISPLAY_NAME="${GEMINI_DISPLAY_NAME:-Gardner Smart Home Assistant}"
DESCRIPTION="${GEMINI_DESCRIPTION:-Smart home advisor grounded in Google Search for product compatibility, firmware updates, and troubleshooting.}"

if [[ -z "${APP_ID}" || "${APP_ID}" == *"YOUR_PROJECT_NUMBER"* ]]; then
  echo "ERROR: GEMINI_ENTERPRISE_APP_ID is not set in .env." >&2
  echo "Run './scripts/publish.sh --list' to discover your Gemini Enterprise app ID." >&2
  exit 1
fi

echo "Publishing agent to Gemini Enterprise..."
echo "  Project:      ${PROJECT_ID}"
echo "  App ID:       ${APP_ID}"
echo "  Display Name: ${DISPLAY_NAME}"

exec agents-cli publish gemini-enterprise \
  --project-id "${PROJECT_ID}" \
  --gemini-enterprise-app-id "${APP_ID}" \
  --display-name "${DISPLAY_NAME}" \
  --description "${DESCRIPTION}" \
  "$@"
