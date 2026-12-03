#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DOCS_DIR="${PROJECT_DIR}/rag-data-store/gardner-smart-home"

PROJECT_ID="${1:-$(gcloud config get-value project --quiet)}"
LOCATION="${2:-global}"
DATA_STORE_ID="${3:-gardner-smart-home}"
BUCKET_NAME="${4:-gardner-smart-home-${PROJECT_ID}}"

if [[ -z "${PROJECT_ID}" ]]; then
  echo "Error: Could not determine GCP project ID. Pass it as the first argument."
  exit 1
fi

get_token() {
  gcloud auth application-default print-access-token 2>/dev/null || gcloud auth print-access-token
}

echo "==> Project:       ${PROJECT_ID}"
echo "==> Location:      ${LOCATION}"
echo "==> Data Store ID: ${DATA_STORE_ID}"
echo "==> GCS Bucket:    gs://${BUCKET_NAME}"

echo "==> Enabling Discovery Engine API..."
gcloud services enable discoveryengine.googleapis.com --project="${PROJECT_ID}" --quiet

echo "==> Ensuring GCS bucket exists..."
if ! gcloud storage buckets describe "gs://${BUCKET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${BUCKET_NAME}" \
    --project="${PROJECT_ID}" \
    --location="US" \
    --uniform-bucket-level-access \
    --quiet
fi

echo "==> Uploading Gardner Smart Home RAG documents to GCS..."
gcloud storage cp "${DOCS_DIR}"/*.txt "gs://${BUCKET_NAME}/gardner-smart-home/" --project="${PROJECT_ID}" --quiet

TOKEN="$(get_token)"
DATASTORE_URL="https://discoveryengine.googleapis.com/v1/projects/${PROJECT_ID}/locations/${LOCATION}/collections/default_collection/dataStores/${DATA_STORE_ID}"

echo "==> Ensuring Discovery Engine Data Store exists..."
HTTP_CODE="$(curl -sS -o /dev/null -w "%{http_code}" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "${DATASTORE_URL}")"

if [[ "${HTTP_CODE}" != "200" ]]; then
  CREATE_URL="https://discoveryengine.googleapis.com/v1/projects/${PROJECT_ID}/locations/${LOCATION}/collections/default_collection/dataStores?dataStoreId=${DATA_STORE_ID}"
  CREATE_RESP="$(curl -sS -X POST \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "X-Goog-User-Project: ${PROJECT_ID}" \
    -H "Content-Type: application/json" \
    "${CREATE_URL}" \
    -d '{
      "displayName": "Gardner Smart Home Docs",
      "industryVertical": "GENERIC",
      "solutionTypes": ["SOLUTION_TYPE_SEARCH"],
      "contentConfig": "CONTENT_REQUIRED"
    }')"
  echo "Create datastore response: ${CREATE_RESP}"

  # Poll briefly until datastore is readable
  for _ in $(seq 1 24); do
    sleep 5
    TOKEN="$(get_token)"
    CHECK_CODE="$(curl -sS -o /dev/null -w "%{http_code}" \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "X-Goog-User-Project: ${PROJECT_ID}" \
      "${DATASTORE_URL}")"
    if [[ "${CHECK_CODE}" == "200" ]]; then
      echo "Discovery Engine Data Store is ready."
      break
    fi
  done
else
  echo "Discovery Engine Data Store already exists."
fi

echo "==> Importing documents into Discovery Engine..."
"${PROJECT_DIR}/terraform/scripts/import_discovery_docs.sh" \
  "${PROJECT_ID}" \
  "${LOCATION}" \
  "${DATA_STORE_ID}" \
  "${BUCKET_NAME}"

echo ""
echo "==> Done! Export this environment variable if needed:"
echo "export DISCOVERY_ENGINE_DATASTORE_FULL_NAME=\"projects/${PROJECT_ID}/locations/${LOCATION}/collections/default_collection/dataStores/${DATA_STORE_ID}\""
