#!/usr/bin/env bash
set -euo pipefail

# Import already-provisioned wayfinder-2027 resources into Terraform/OpenTofu state.
# Run once after: tofu -chdir=infra/terraform init -backend-config=backend.hcl
PROJECT="${GCP_PROJECT:-wayfinder-2027}"
REGION="${GCP_REGION:-us-central1}"
SERVICE="${CLOUD_RUN_SERVICE:-wayfinder-studio}"
DOMAIN="${CUSTOM_DOMAIN:-wayfinder.cloud.run}"
KEYRING="${KMS_KEYRING:-wayfinder-vault}"
KEY="${KMS_KEY:-cabinet-secrets}"

if command -v tofu >/dev/null 2>&1; then
  TF="tofu"
elif command -v terraform >/dev/null 2>&1; then
  TF="terraform"
else
  echo "Neither tofu nor terraform found on PATH." >&2
  exit 1
fi

run_import() {
  local addr="$1"
  local id="$2"
  echo "Importing ${addr} <- ${id}"
  "${TF}" -chdir=infra/terraform import "${addr}" "${id}" || true
}

run_import "google_firestore_database.default" "projects/${PROJECT}/databases/(default)"
run_import "google_kms_key_ring.vault" "projects/${PROJECT}/locations/${REGION}/keyRings/${KEYRING}"
run_import "google_kms_crypto_key.cabinet_secrets" "projects/${PROJECT}/locations/${REGION}/keyRings/${KEYRING}/cryptoKeys/${KEY}"
run_import "google_cloud_run_v2_service.studio" "projects/${PROJECT}/locations/${REGION}/services/${SERVICE}"
if [[ -n "${DOMAIN}" ]]; then
  run_import "google_cloud_run_domain_mapping.custom_domain[0]" "locations/${REGION}/namespaces/${PROJECT}/domainmappings/${DOMAIN}"
fi
run_import "google_firebase_project.default" "projects/${PROJECT}"
run_import "google_identity_platform_config.auth" "projects/${PROJECT}"

echo "Done! Review with: just tf-plan"
