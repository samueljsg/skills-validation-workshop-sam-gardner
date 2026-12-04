#!/usr/bin/env bash
set -euo pipefail

# Provisions the Vertex AI Search (Discovery Engine) datastore for ADS policies
# and imports rag-data-store/ads-policies/*.md as .txt documents.
#
# Usage:
#   ./scripts/setup_datastore.sh [PROJECT_ID] [LOCATION] [DATA_STORE_ID] [BUCKET_NAME]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DOCS_DIR="${PROJECT_DIR}/rag-data-store/ads-policies"

if [[ -f "${PROJECT_DIR}/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "${PROJECT_DIR}/.env"
  set +a
fi

PROJECT_ID="${1:-${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project --quiet)}}"
LOCATION="${2:-global}"
DATA_STORE_ID="${3:-ads-policy-docs}"
BUCKET_NAME="${4:-ads-policy-docs-${PROJECT_ID}}"

if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "your-gcp-project-id" ]]; then
  echo "Error: Set GOOGLE_CLOUD_PROJECT in .env or pass PROJECT_ID as the first argument." >&2
  exit 1
fi

get_token() {
  gcloud auth application-default print-access-token 2>/dev/null || gcloud auth print-access-token
}

echo "Project:       ${PROJECT_ID}"
echo "Location:      ${LOCATION}"
echo "Data Store ID: ${DATA_STORE_ID}"
echo "GCS Bucket:    gs://${BUCKET_NAME}"

gcloud services enable discoveryengine.googleapis.com --project="${PROJECT_ID}" --quiet

if ! gcloud storage buckets describe "gs://${BUCKET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${BUCKET_NAME}" \
    --project="${PROJECT_ID}" \
    --location="US" \
    --uniform-bucket-level-access \
    --quiet
fi

# Discovery Engine content import expects .txt/.html/.pdf; stage .md files as .txt
TMP_UPLOAD_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_UPLOAD_DIR}"' EXIT
for md_file in "${DOCS_DIR}"/*.md; do
  base="$(basename "${md_file}" .md)"
  cp "${md_file}" "${TMP_UPLOAD_DIR}/${base}.txt"
done

echo "Uploading ADS policy SOPs to gs://${BUCKET_NAME}/ads-policies/..."
gcloud storage cp "${TMP_UPLOAD_DIR}"/*.txt "gs://${BUCKET_NAME}/ads-policies/" --project="${PROJECT_ID}" --quiet

TOKEN="$(get_token)"
DATASTORE_URL="https://discoveryengine.googleapis.com/v1/projects/${PROJECT_ID}/locations/${LOCATION}/collections/default_collection/dataStores/${DATA_STORE_ID}"

HTTP_CODE="$(curl -sS -o /dev/null -w "%{http_code}" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "${DATASTORE_URL}")"

if [[ "${HTTP_CODE}" != "200" ]]; then
  echo "Creating Discovery Engine datastore ${DATA_STORE_ID}..."
  CREATE_URL="https://discoveryengine.googleapis.com/v1/projects/${PROJECT_ID}/locations/${LOCATION}/collections/default_collection/dataStores?dataStoreId=${DATA_STORE_ID}"
  curl -sS -X POST \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "X-Goog-User-Project: ${PROJECT_ID}" \
    -H "Content-Type: application/json" \
    "${CREATE_URL}" \
    -d '{
      "displayName": "Alaska Department of Snow Policy SOPs",
      "industryVertical": "GENERIC",
      "solutionTypes": ["SOLUTION_TYPE_SEARCH"],
      "contentConfig": "CONTENT_REQUIRED"
    }'
  echo ""

  for _ in $(seq 1 24); do
    sleep 5
    TOKEN="$(get_token)"
    CHECK_CODE="$(curl -sS -o /dev/null -w "%{http_code}" \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "X-Goog-User-Project: ${PROJECT_ID}" \
      "${DATASTORE_URL}")"
    if [[ "${CHECK_CODE}" == "200" ]]; then
      echo "Datastore is ready."
      break
    fi
  done
else
  echo "Datastore ${DATA_STORE_ID} already exists."
fi

IMPORT_URI="gs://${BUCKET_NAME}/ads-policies/*.txt"
IMPORT_URL="${DATASTORE_URL}/branches/0/documents:import"
TOKEN="$(get_token)"

echo "Starting Discovery Engine import from ${IMPORT_URI}..."
RESPONSE="$(curl -sS -X POST \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  -H "Content-Type: application/json" \
  "${IMPORT_URL}" \
  -d "{
    \"gcsSource\": {
      \"inputUris\": [\"${IMPORT_URI}\"],
      \"dataSchema\": \"content\"
    },
    \"reconciliationMode\": \"FULL\"
  }")"

OP_NAME="$(python3 -c 'import json,sys; print(json.loads(sys.stdin.read()).get("name", ""))' <<< "${RESPONSE}")"
if [[ -z "${OP_NAME}" ]]; then
  echo "Import request failed: ${RESPONSE}" >&2
  exit 1
fi

echo "Import operation: ${OP_NAME}"
STATUS_URL="https://discoveryengine.googleapis.com/v1/${OP_NAME}"

for _ in $(seq 1 120); do
  sleep 5
  TOKEN="$(get_token)"
  STATUS="$(curl -sS \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "X-Goog-User-Project: ${PROJECT_ID}" \
    "${STATUS_URL}")"

  DONE="$(python3 -c 'import json,sys; print(str(json.loads(sys.stdin.read()).get("done", False)).lower())' <<< "${STATUS}")"
  if [[ "${DONE}" == "true" ]]; then
    ERR_CODE="$(python3 -c 'import json,sys; print(json.loads(sys.stdin.read()).get("error", {}).get("code", ""))' <<< "${STATUS}")"
    if [[ -n "${ERR_CODE}" ]]; then
      echo "Import failed: ${STATUS}" >&2
      exit 1
    fi
    echo "Import completed."
    echo "DISCOVERY_ENGINE_DATASTORE_FULL_NAME=projects/${PROJECT_ID}/locations/${LOCATION}/collections/default_collection/dataStores/${DATA_STORE_ID}"
    exit 0
  fi
done

echo "Timed out waiting for Discovery Engine import." >&2
exit 1
