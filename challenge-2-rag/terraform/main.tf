resource "random_id" "bucket_suffix" {
  byte_length = 3
}

locals {
  docs_dir   = "${path.module}/../rag-data-store/gardner-smart-home"
  doc_files  = fileset(local.docs_dir, "*.txt")
  docs_hash  = sha1(join("", [for f in sort(tolist(local.doc_files)) : filesha256("${local.docs_dir}/${f}")]))
}

resource "google_project_service" "cloud_resource_manager" {
  project            = var.project_id
  service            = "cloudresourcemanager.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "service_usage" {
  project            = var.project_id
  service            = "serviceusage.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "discovery_engine" {
  project            = var.project_id
  service            = "discoveryengine.googleapis.com"
  disable_on_destroy = false

  depends_on = [
    google_project_service.cloud_resource_manager,
    google_project_service.service_usage,
  ]
}

resource "google_storage_bucket" "smart_home_docs" {
  name                        = "gardner-smart-home-${random_id.bucket_suffix.hex}"
  location                    = var.bucket_location
  uniform_bucket_level_access = true
  force_destroy               = true
}

resource "google_storage_bucket_object" "doc_files" {
  for_each = local.doc_files

  name         = "gardner-smart-home/${each.value}"
  bucket       = google_storage_bucket.smart_home_docs.name
  source       = "${local.docs_dir}/${each.value}"
  content_type = "text/plain"
}

resource "google_discovery_engine_data_store" "smart_home_docs" {
  provider = google-beta

  depends_on = [google_project_service.discovery_engine]

  location          = var.location
  data_store_id     = "gardner-smart-home-${random_id.bucket_suffix.hex}"
  display_name      = "Gardner Smart Home Docs ${random_id.bucket_suffix.hex}"
  industry_vertical = "GENERIC"
  content_config    = "CONTENT_REQUIRED"
}

resource "terraform_data" "import_documents" {
  triggers_replace = [
    google_storage_bucket.smart_home_docs.name,
    google_discovery_engine_data_store.smart_home_docs.data_store_id,
    local.docs_hash,
  ]

  provisioner "local-exec" {
    command = "${path.module}/scripts/import_discovery_docs.sh ${var.project_id} ${var.location} ${google_discovery_engine_data_store.smart_home_docs.data_store_id} ${google_storage_bucket.smart_home_docs.name}"
  }

  depends_on = [
    google_storage_bucket_object.doc_files,
    google_discovery_engine_data_store.smart_home_docs,
  ]
}
