# Runs the Python code: one image, used twice.
#  * a Container Apps Job (the pipeline) started on a schedule
#  * a Container App (the Streamlit dashboard) reachable over HTTPS

locals {
  # Azure Container Apps only accepts fixed CPU/memory pairs: 2 GiB per vCPU.
  memory_for_cpu = {
    "0.5" = "1Gi"
    "1"   = "2Gi"
    "1.5" = "3Gi"
    "2"   = "4Gi"
  }
}

# The "Consumption" workload profile forces a STANDARD environment.
# Without it, Azure may create an "express" environment, which does not
# support jobs (error ExpressEnvironmentResourceNotSupported).
# Billing stays pay-per-second, exactly like before.
resource "azurerm_container_app_environment" "this" {
  name                       = "cae-${var.name_prefix}-std"
  location                   = var.location
  resource_group_name        = var.resource_group_name
  log_analytics_workspace_id = var.log_analytics_workspace_id
  tags                       = var.tags

  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

# The workload profile above is NOT enough: Azure still creates an "express"
# environment unless the request sets environmentMode = "WorkloadProfiles".
# The azurerm provider cannot set this property, so we send it ourselves with
# a PATCH (azapi provider). This also converts an environment that was
# already created as express, in place.
resource "azapi_resource_action" "workload_profiles_mode" {
  type        = "Microsoft.App/managedEnvironments@2025-10-02-preview"
  resource_id = azurerm_container_app_environment.this.id
  method      = "PATCH"

  body = {
    properties = {
      environmentMode = "WorkloadProfiles"
    }
  }
}

# ---------------------------------------------------------------- pipeline job
resource "azurerm_container_app_job" "pipeline" {
  name                         = "caj-${var.name_prefix}-pipeline"
  location                     = var.location
  resource_group_name          = var.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.this.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 1800
  replica_retry_limit          = 0
  tags                         = var.tags

  # The job can only be created once the environment is no longer express.
  depends_on = [azapi_resource_action.workload_profiles_mode]

  schedule_trigger_config {
    cron_expression          = var.pipeline_cron
    parallelism              = 1
    replica_completion_count = 1
  }

  secret {
    name  = "registry-password"
    value = var.registry_password
  }
  secret {
    name  = "storage-connection-string"
    value = var.storage_connection_string
  }

  registry {
    server               = var.registry_server
    username             = var.registry_username
    password_secret_name = "registry-password"
  }

  template {
    container {
      name    = "pipeline"
      image   = var.image
      command = ["python", "-m", "flights.pipeline"]
      cpu     = var.pipeline_cpu
      memory  = local.memory_for_cpu[tostring(var.pipeline_cpu)]

      env {
        name  = "STORAGE_MODE"
        value = "azure"
      }
      env {
        name        = "AZURE_STORAGE_CONNECTION_STRING"
        secret_name = "storage-connection-string"
      }
      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }
      env {
        name  = "TRAIN_MODEL"
        value = tostring(var.train_model)
      }
      env {
        name  = "MAX_TRAIN_ROWS"
        value = tostring(var.max_train_rows)
      }
    }
  }
}

# ---------------------------------------------------------------- dashboard
resource "azurerm_container_app" "dashboard" {
  name                         = "ca-${var.name_prefix}-dashboard"
  resource_group_name          = var.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.this.id
  workload_profile_name        = "Consumption"
  revision_mode                = "Single"
  tags                         = var.tags

  secret {
    name  = "registry-password"
    value = var.registry_password
  }
  secret {
    name  = "storage-connection-string"
    value = var.storage_connection_string
  }
  secret {
    name  = "dashboard-admin-password"
    value = var.dashboard_admin_password
  }

  registry {
    server               = var.registry_server
    username             = var.registry_username
    password_secret_name = "registry-password"
  }

  ingress {
    external_enabled = true
    target_port      = 8501
    transport        = "auto"
    traffic_weight {
      percentage      = 100
      latest_revision = true
    }
  }

  template {
    min_replicas = var.dashboard_min_replicas
    max_replicas = var.dashboard_max_replicas

    container {
      name   = "dashboard"
      image  = var.image
      cpu    = var.dashboard_cpu
      memory = local.memory_for_cpu[tostring(var.dashboard_cpu)]

      env {
        name  = "STORAGE_MODE"
        value = "azure"
      }
      env {
        name        = "AZURE_STORAGE_CONNECTION_STRING"
        secret_name = "storage-connection-string"
      }
      env {
        name        = "ADMIN_PASSWORD"
        secret_name = "dashboard-admin-password"
      }
      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }
      env {
        name  = "PIPELINE_SCHEDULE"
        value = "cron '${var.pipeline_cron}' (UTC)"
      }
    }
  }
}