#!/usr/bin/env bash
set -euo pipefail

# Register the deployed ADS agent in Gemini Enterprise.
#
# Usage:
#   ./scripts/publish.sh --list
#   ./scripts/publish.sh
#   ./scripts/publish.sh --interactive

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
DISPLAY_NAME="${GEMINI_DISPLAY_NAME:-ADS Storm Operations Coordinator}"
DESCRIPTION="${GEMINI_DESCRIPTION:-Alaska Department of Snow storm-response coordinator: plow dispatch within SOP guardrails, 511 road status and OpenStreetMap routing, SOP-compliant public alerts, ADS policy lookup, and live NWS conditions.}"

if [[ -z "${APP_ID}" ]]; then
  echo "ERROR: GEMINI_ENTERPRISE_APP_ID is not set in .env." >&2
  echo "Run './scripts/publish.sh --list' to discover your Gemini Enterprise app ID." >&2
  exit 1
fi

echo "Publishing agent to Gemini Enterprise..."
echo "  Project:      ${PROJECT_ID}"
echo "  App ID:       ${APP_ID}"
echo "  Display Name: ${DISPLAY_NAME}"

agents-cli publish gemini-enterprise \
  --project-id "${PROJECT_ID}" \
  --gemini-enterprise-app-id "${APP_ID}" \
  --display-name "${DISPLAY_NAME}" \
  --description "${DESCRIPTION}" \
  "$@"

echo "Applying ADS branding (logo, icon, starter prompts)..."
"${SCRIPT_DIR}/brand_gemini_enterprise.sh"
