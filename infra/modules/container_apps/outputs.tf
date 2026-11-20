output "dashboard_url" {
  value = "https://${azurerm_container_app.dashboard.ingress[0].fqdn}"
}

output "job_name" {
  value = azurerm_container_app_job.pipeline.name
}

output "environment_id" {
  value = azurerm_container_app_environment.this.id
}
