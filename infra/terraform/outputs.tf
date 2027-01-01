output "cloud_run_url" {
  description = "Default Cloud Run service URL."
  value       = google_cloud_run_v2_service.studio.uri
}

output "custom_domain_url" {
  description = "Custom domain URL mapped to Cloud Run."
  value       = var.custom_domain != "" ? "https://${var.custom_domain}" : ""
}

output "kms_key_id" {
  description = "Cloud KMS crypto key ID used for Private Cabinet envelope encryption."
  value       = google_kms_crypto_key.cabinet_secrets.id
}

output "github_wif_provider" {
  description = "Set this as GitHub repository secret GCP_WIF_PROVIDER."
  value       = google_iam_workload_identity_pool_provider.github_oidc.name
}

output "github_deploy_sa" {
  description = "Set this as GitHub repository secret GCP_DEPLOY_SA."
  value       = google_service_account.github_deployer.email
}
