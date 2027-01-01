variable "project_id" {
  description = "GCP project ID hosting Wayfinder."
  type        = string
  default     = "wayfinder-2027"
}

variable "region" {
  description = "Primary GCP region for Cloud Run, Firestore, and Cloud KMS."
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Cloud Run service name."
  type        = string
  default     = "wayfinder-studio"
}

variable "custom_domain" {
  description = "Custom domain mapped to Cloud Run (set empty string to disable)."
  type        = string
  default     = "wayfinder.cloud.run"
}

variable "github_org" {
  description = "GitHub organization owning the repository."
  type        = string
  default     = "wayfinder-a11y"
}

variable "github_repo" {
  description = "GitHub repository name."
  type        = string
  default     = "wayfinder"
}

variable "kms_keyring_name" {
  description = "Cloud KMS key ring name for Private Cabinet envelope encryption."
  type        = string
  default     = "wayfinder-vault"
}

variable "kms_key_name" {
  description = "Cloud KMS symmetric crypto key name."
  type        = string
  default     = "cabinet-secrets"
}

variable "runtime_service_account_email" {
  description = "Cloud Run runtime service account email (defaults to the project's default Compute SA)."
  type        = string
  default     = ""
}

variable "initial_container_image" {
  description = "Bootstrap image used only on first Cloud Run creation (ignored after CI/CD deploys)."
  type        = string
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "min_instances" {
  description = "Minimum warm Cloud Run instances."
  type        = number
  default     = 1
}

variable "max_instances" {
  description = "Maximum Cloud Run instances."
  type        = number
  default     = 10
}

variable "max_concurrency" {
  description = "Maximum concurrent requests per instance (matches Chromium slot limit)."
  type        = number
  default     = 3
}

variable "cpu" {
  description = "vCPU limit per Cloud Run instance."
  type        = string
  default     = "4"
}

variable "memory" {
  description = "Memory limit per Cloud Run instance."
  type        = string
  default     = "4Gi"
}

variable "authorized_domains" {
  description = "Firebase Auth / Identity Platform authorized domains."
  type        = list(string)
  default = [
    "127.0.0.1",
    "localhost",
    "wayfinder-2027.firebaseapp.com",
    "wayfinder-studio-771938198370.us-central1.run.app",
    "wayfinder.cloud.run",
  ]
}
