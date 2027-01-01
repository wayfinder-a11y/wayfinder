resource "google_firestore_database" "default" {
  project     = var.project_id
  name        = "(default)"
  location_id = var.region
  type        = "FIRESTORE_NATIVE"

  depends_on = [google_project_service.enabled]

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_kms_key_ring" "vault" {
  project  = var.project_id
  name     = var.kms_keyring_name
  location = var.region

  depends_on = [google_project_service.enabled]
}

resource "google_kms_crypto_key" "cabinet_secrets" {
  name            = var.kms_key_name
  key_ring        = google_kms_key_ring.vault.id
  purpose         = "ENCRYPT_DECRYPT"
  rotation_period = "7776000s" # 90 days

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_project_iam_member" "runtime_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${local.runtime_sa}"
}

resource "google_kms_crypto_key_iam_member" "runtime_kms" {
  crypto_key_id = google_kms_crypto_key.cabinet_secrets.id
  role          = "roles/cloudkms.cryptoKeyEncrypterDecrypter"
  member        = "serviceAccount:${local.runtime_sa}"
}
