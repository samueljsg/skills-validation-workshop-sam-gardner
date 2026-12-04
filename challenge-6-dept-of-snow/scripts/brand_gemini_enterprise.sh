#!/usr/bin/env bash
set -euo pipefail

# Apply Alaska Department of Snow branding to the Gemini Enterprise app and the
# registered ADS agent. Safe to re-run after every deploy/publish.
#
#   1. Uploads docs/ads-seal.png (the ADS seal from the workshop case study) to a
#      public-read GCS bucket.
#   2. Sets the seal as the Gemini Enterprise app logo (widget config uiBranding).
#   3. Sets the registered agent's display name, description, icon, and starter prompts.
#
# Usage:
#   ./scripts/brand_gemini_enterprise.sh            # apply branding
#   ./scripts/brand_gemini_enterprise.sh --show     # print current branding only
#
# Requires in .env: GOOGLE_CLOUD_PROJECT, GEMINI_ENTERPRISE_APP_ID
# Optional:         ADS_ASSET_BUCKET (default ads-public-assets-<project>),
#                   GEMINI_AGENT_ID  (default: the agent bound to deployment_metadata.json)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:?GOOGLE_CLOUD_PROJECT is not set}"
APP_ID="${GEMINI_ENTERPRISE_APP_ID:?GEMINI_ENTERPRISE_APP_ID is not set (run ./scripts/publish.sh --list)}"
BUCKET="${ADS_ASSET_BUCKET:-ads-public-assets-${PROJECT_ID}}"
LOGO_SRC="docs/ads-seal.png"
LOGO_URL="https://storage.googleapis.com/${BUCKET}/ads-seal.png"

AGENT_DISPLAY_NAME="${GEMINI_DISPLAY_NAME:-ADS Storm Operations Coordinator}"
AGENT_DESCRIPTION="${GEMINI_DESCRIPTION:-Alaska Department of Snow storm-response coordinator: plow dispatch within SOP guardrails, 511 road status and OpenStreetMap routing, SOP-compliant public alerts, ADS policy lookup, and live NWS conditions.}"

API="https://discoveryengine.googleapis.com/v1alpha"
TOKEN="$(gcloud auth print-access-token)"
AUTH=(-H "Authorization: Bearer ${TOKEN}" -H "X-Goog-User-Project: ${PROJECT_ID}" -H "Content-Type: application/json")

find_agent() {
  if [[ -n "${GEMINI_AGENT_ID:-}" ]]; then
    echo "${APP_ID}/assistants/default_assistant/agents/${GEMINI_AGENT_ID}"
    return
  fi
  local engine
  engine="$(python3 -c "import json;print(json.load(open('deployment_metadata.json'))['remote_agent_runtime_id'])")"
  curl -sf "${AUTH[@]}" "${API}/${APP_ID}/assistants/default_assistant/agents" | ENGINE="${engine}" python3 -c '
import json, os, sys
engine = os.environ["ENGINE"]
for agent in json.load(sys.stdin).get("agents", []):
    adk = agent.get("adkAgentDefinition") or {}
    if (adk.get("provisionedReasoningEngine") or {}).get("reasoningEngine") == engine:
        print(agent["name"]); break
'
}

AGENT_NAME="$(find_agent)"
if [[ -z "${AGENT_NAME}" ]]; then
  echo "ERROR: no Gemini Enterprise agent is bound to the reasoning engine in deployment_metadata.json." >&2
  echo "Run ./scripts/publish.sh first, or set GEMINI_AGENT_ID." >&2
  exit 1
fi

show() {
  echo "App logo:"
  curl -sf "${AUTH[@]}" "${API}/${APP_ID}/widgetConfigs/default_search_widget_config" \
    | python3 -c 'import json,sys; print("  ", (json.load(sys.stdin).get("uiBranding") or {}))'
  echo "Agent (${AGENT_NAME##*/}):"
  curl -sf "${AUTH[@]}" "${API}/${AGENT_NAME}" | python3 -c '
import json, sys
a = json.load(sys.stdin)
for k in ("displayName", "description", "icon", "starterPrompts"):
    print(f"   {k}: {a.get(k)}")
'
}

if [[ "${1:-}" == "--show" ]]; then
  show
  exit 0
fi

echo "==> 1/3 Uploading ADS seal to gs://${BUCKET}"
if ! gcloud storage buckets describe "gs://${BUCKET}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${BUCKET}" --project "${PROJECT_ID}" --location US --uniform-bucket-level-access
  gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" --member=allUsers --role=roles/storage.objectViewer >/dev/null
fi
gcloud storage cp "${LOGO_SRC}" "gs://${BUCKET}/ads-seal.png" --cache-control="public, max-age=300" >/dev/null

echo "==> 2/3 Setting Gemini Enterprise app logo"
curl -sf -X PATCH "${AUTH[@]}" \
  "${API}/${APP_ID}/widgetConfigs/default_search_widget_config?updateMask=uiBranding" \
  -d "{\"uiBranding\": {\"logo\": {\"url\": \"${LOGO_URL}\"}}}" >/dev/null

echo "==> 3/3 Updating agent ${AGENT_NAME##*/}"
AGENT_BODY="$(LOGO_URL="${LOGO_URL}" NAME="${AGENT_DISPLAY_NAME}" DESC="${AGENT_DESCRIPTION}" python3 -c '
import json, os
prompts = [
    "Give me a storm status brief: district levels, fleet availability, and hazardous segments.",
    "Dispatch ROTARY-KEN-02 to Turnagain Pass (SEWARD-MP56-75) on EMERGENCY priority.",
    "What is the chain law on Thompson Pass and how far is it from Palmer?",
    "Under ADS policy, should we use MgCl2 brine or sand on Parks Hwy near Fairbanks right now?",
]
print(json.dumps({
    "displayName": os.environ["NAME"],
    "description": os.environ["DESC"],
    "icon": {"uri": os.environ["LOGO_URL"]},
    "starterPrompts": [{"text": p} for p in prompts],
}))
')"
if ! curl -sf -X PATCH "${AUTH[@]}" \
  "${API}/${AGENT_NAME}?updateMask=displayName,description,icon,starterPrompts" \
  -d "${AGENT_BODY}" >/dev/null; then
  echo "    starterPrompts not accepted by this API version; applying name/description/icon only."
  curl -sf -X PATCH "${AUTH[@]}" \
    "${API}/${AGENT_NAME}?updateMask=displayName,description,icon" \
    -d "${AGENT_BODY}" >/dev/null
fi

echo ""
show
