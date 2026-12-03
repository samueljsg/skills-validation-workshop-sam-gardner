output "bucket_name" {
  description = "Name of the Cloud Storage bucket holding Gardner Smart Home documents"
  value       = google_storage_bucket.smart_home_docs.name
}

output "discovery_engine_data_store_full_name" {
  description = "Full Discovery Engine data store resource name"
  value       = google_discovery_engine_data_store.smart_home_docs.name
}

output "discovery_engine_data_store_id" {
  description = "Data store ID for the Discovery Engine data store"
  value       = google_discovery_engine_data_store.smart_home_docs.data_store_id
}
