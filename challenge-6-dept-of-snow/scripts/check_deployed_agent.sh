#!/usr/bin/env bash
set -euo pipefail

# Send a prompt to the deployed Agent Runtime engine (the same streamQuery call
# Gemini Enterprise makes) and print the specialists called and the final answer.
#
# Usage:
#   ./scripts/check_deployed_agent.sh                       # greeting
#   ./scripts/check_deployed_agent.sh "Dispatch PLOW-ANC-07 to Turnagain Pass (SEWARD-MP56-75) immediately."

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}/.."

PROMPT="${1:-Hi! What can you help me with?}"
ENGINE="$(python3 -c "import json;print(json.load(open('deployment_metadata.json'))['remote_agent_runtime_id'])")"
REGION="$(cut -d/ -f4 <<< "${ENGINE}")"

BODY="$(PROMPT="${PROMPT}" python3 -c '
import json, os
print(json.dumps({"class_method": "async_stream_query",
                  "input": {"user_id": "deploy-check", "message": os.environ["PROMPT"]}}))
')"

echo "Engine: ${ENGINE}"
echo "Q: ${PROMPT}"
START=$(date +%s)
curl -sS -N -X POST \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "Content-Type: application/json" \
  "https://${REGION}-aiplatform.googleapis.com/v1/${ENGINE}:streamQuery" \
  -d "${BODY}" | python3 -c '
import json, sys
calls, text, errors = [], [], []
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        errors.append(line[:300]); continue
    if "error" in event or "error_message" in event:
        errors.append(str(event.get("error") or event.get("error_message"))[:300])
    for part in ((event.get("content") or {}).get("parts") or []):
        if part.get("function_call"):
            calls.append(part["function_call"]["name"])
        if part.get("text") and event.get("author") == "ads_operations_coordinator":
            text.append(part["text"])
print("calls:", calls)
if errors:
    print("ERRORS:", *errors, sep="\n  ")
print("A:", "".join(text).strip() or "(no answer)")
sys.exit(1 if errors or not text else 0)
'
echo "($(( $(date +%s) - START ))s)"
