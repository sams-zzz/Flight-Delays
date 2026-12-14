# PROD: deployed after dev, only once someone approves in Azure DevOps.
environment = "prod"
location    = "switzerlandnorth"

archive_retention_days = 30

pipeline_cron = "*/10 * * * *"
pipeline_cpu  = 2
train_model   = true

dashboard_cpu          = 0.5
dashboard_min_replicas = 0
dashboard_max_replicas = 1

key_vault_purge_protection = true
key_vault_admin_object_ids = []

tags = {
  owner = "group-flights"
}
