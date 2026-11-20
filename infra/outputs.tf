output "dashboard_url" {
  description = "Open this in your browser."
  value       = module.container_apps.dashboard_url
}

output "resource_group_name" {
  value = azurerm_resource_group.main.name
}

output "storage_account_name" {
  description = "Upload the data here (scripts/upload_source.sh)."
  value       = module.storage.name
}

output "key_vault_name" {
  description = "Read the dashboard password: az keyvault secret show --vault-name <this> --name dashboard-admin-password --query value -o tsv"
  value       = module.keyvault.name
}

output "pipeline_job_name" {
  description = "Start the pipeline now: az containerapp job start -g <resource_group_name> -n <this>"
  value       = module.container_apps.job_name
}

output "image" {
  value = local.image
}
