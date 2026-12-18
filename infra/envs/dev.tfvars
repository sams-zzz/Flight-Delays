# DEV: deployed automatically after every merge to main.
environment = "dev"
location    = "switzerlandnorth"

archive_retention_days = 3

pipeline_cron = "*/10 * * * *"
pipeline_cpu  = 1
train_model   = true

dashboard_cpu          = 0.5
dashboard_min_replicas = 0
dashboard_max_replicas = 2

key_vault_purge_protection = false
key_vault_admin_object_ids = ["17e421ef-92c3-47ed-b9e0-87c2900287a5"]

tags = {
  owner = "group-flights"
}
