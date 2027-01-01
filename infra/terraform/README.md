# Wayfinder Infrastructure (Terraform / OpenTofu)

Manages the GCP infrastructure for **Wayfinder** (`wayfinder-2027` / `us-central1`) using Terraform >= 1.8 or OpenTofu >= 1.8:

- **Required GCP APIs** (`apis.tf`)
- **Cloud Firestore Native `(default)`** + **Cloud KMS** `wayfinder-vault/cabinet-secrets` + runtime IAM (`kms_firestore.tf`)
- **Cloud Run v2** `wayfinder-studio` + public invoker + `wayfinder.cloud.run` domain mapping (`cloud_run.tf`)
  - `ignore_changes` protects active image revisions and runtime secret env vars (`GEMINI_API_KEY`, `GITHUB_APP_*`, Firebase Web config) managed by CI/CD.
- **Firebase project & Identity Platform Auth** (Email/Password + Anonymous Guest Demo + authorized domains) (`firebase.tf`)
- **GitHub Actions Workload Identity Federation (WIF)** — keyless OIDC authentication scoped strictly to `wayfinder-a11y/wayfinder` (`github_wif.tf`)

## Quickstart

```sh
# 1. Create a versioned GCS bucket for remote state (once)
gcloud storage buckets create gs://wayfinder-2027-tfstate \
  --project=wayfinder-2027 --location=us-central1 \
  --uniform-bucket-level-access --quiet
gcloud storage buckets update gs://wayfinder-2027-tfstate --versioning --quiet

# 2. Configure local backend (gitignored) and init
cp infra/terraform/backend.hcl.example infra/terraform/backend.hcl
tofu -chdir=infra/terraform init -backend-config=backend.hcl

# 3. Import already-provisioned production resources (first time only)
./infra/terraform/import-existing.sh

# 4. Plan & apply
just tf-plan
tofu -chdir=infra/terraform apply
```

## Wire Automated GitHub Releases → Cloud Run Deploys

After `apply`, copy the two outputs into GitHub Actions repository secrets:

```sh
gh secret set GCP_WIF_PROVIDER --repo wayfinder-a11y/wayfinder --body "$(tofu -chdir=infra/terraform output -raw github_wif_provider)"
gh secret set GCP_DEPLOY_SA    --repo wayfinder-a11y/wayfinder --body "$(tofu -chdir=infra/terraform output -raw github_deploy_sa)"
```

## Offline Validation (No Credentials Required)

```sh
just tf-fmt
just tf-validate
```
