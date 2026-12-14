# DEV: deployed automatically after every merge to main.
environment = "dev"
location    = "switzerlandnorth"

archive_retention_days = 7

pipeline_cron = "*/10 * * * *"
pipeline_cpu  = 1
train_model   = true

dashboard_cpu          = 0.5
dashboard_min_replicas = 0
dashboard_max_replicas = 1

key_vault_purge_protection = false
key_vault_admin_object_ids = []

tags = {
  owner = "group-flights"
}
