resource "google_cloud_run_v2_service" "studio" {
  project  = var.project_id
  name     = var.service_name
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account                  = local.runtime_sa
    execution_environment            = "EXECUTION_ENVIRONMENT_GEN2"
    session_affinity                 = true
    timeout                          = "900s"
    max_instance_request_concurrency = var.max_concurrency

    scaling {
      min_instance_count = var.min_instances
      max_instance_count = var.max_instances
    }

    containers {
      image = var.initial_container_image

      resources {
        limits = {
          cpu    = var.cpu
          memory = var.memory
        }
        cpu_idle          = false
        startup_cpu_boost = true
      }
    }
  }

  depends_on = [google_project_service.enabled]

  # CI/CD (gcloud run deploy --source . / --update-env-vars) owns the active image,
  # build metadata, and runtime secret env vars so Terraform never reverts live revisions or wipes keys.
  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      template[0].containers[0].env,
      build_config,
      scaling,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.studio.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

resource "google_cloud_run_domain_mapping" "custom_domain" {
  count    = var.custom_domain != "" ? 1 : 0
  provider = google-beta

  project  = var.project_id
  location = var.region
  name     = var.custom_domain

  metadata {
    namespace = var.project_id
  }

  spec {
    route_name = google_cloud_run_v2_service.studio.name
  }

  depends_on = [google_cloud_run_v2_service.studio]

  # Imported domain mappings omit spec.certificate_mode in the API response;
  # ignoring spec avoids replacing the live TLS-provisioned custom domain.
  lifecycle {
    ignore_changes = [
      spec,
      metadata[0].annotations,
      metadata[0].labels,
    ]
  }
}
