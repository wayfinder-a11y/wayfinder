#!/usr/bin/env bash
set -euo pipefail

# Deploy Wayfinder to Google Cloud Run (gen2, WebSockets, CPU always allocated, zero cold start)
# Usage:
#   export GCP_PROJECT="your-hackathon-project-id"
#   export GEMINI_API_KEY="your-gemini-api-key"
#   ./deploy-cloudrun.sh

PROJECT_ID="${GCP_PROJECT:?Set GCP_PROJECT to your dedicated hackathon Google Cloud project ID}"
REGION="${GCP_REGION:-us-central1}"
SERVICE_NAME="${SERVICE_NAME:-wayfinder-studio}"
API_KEY="${GEMINI_API_KEY:?Set GEMINI_API_KEY before deploying}"

echo "Deploying ${SERVICE_NAME} to project=${PROJECT_ID} region=${REGION}..."

gcloud run deploy "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --source=. \
  --allow-unauthenticated \
  --execution-environment=gen2 \
  --no-cpu-throttling \
  --cpu=4 \
  --memory=4Gi \
  --concurrency=3 \
  --min-instances=1 \
  --max-instances=10 \
  --timeout=900 \
  --session-affinity \
  --update-env-vars="GEMINI_API_KEY=${API_KEY},MAX_CONCURRENT_SESSIONS=3,MAX_STEPS=6"

echo "Deployment complete!"
