data "azurerm_client_config" "current" {}

# The container registry is shared by all environments and created once by
# scripts/bootstrap.sh, so we only read it here.
data "azurerm_container_registry" "acr" {
  name                = var.acr_name
  resource_group_name = var.acr_resource_group
}

# Storage account and Key Vault names must be unique in the whole of Azure:
# a random suffix avoids collisions.
resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

# Password for the dashboard's "Data" page (stored in Key Vault).
resource "random_password" "dashboard_admin" {
  length  = 20
  special = false
}

locals {
  name   = "flights-${var.environment}"
  suffix = random_string.suffix.result
  image  = "${data.azurerm_container_registry.acr.login_server}/flights:${var.image_tag}"
  tags = merge(var.tags, {
    project     = "flight-delays"
    environment = var.environment
    managed_by  = "terraform"
  })
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}

module "storage" {
  source = "./modules/storage"

  name                   = "stflights${var.environment}${local.suffix}"
  resource_group_name    = azurerm_resource_group.main.name
  location               = azurerm_resource_group.main.location
  containers             = ["source", "landing", "archive", "silver", "gold"]
  archive_retention_days = var.archive_retention_days
  tags                   = local.tags
}

module "monitoring" {
  source = "./modules/monitoring"

  name                = "log-${local.name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  retention_days      = var.log_retention_days
  daily_quota_gb      = var.log_daily_quota_gb
  tags                = local.tags
}

module "keyvault" {
  source = "./modules/keyvault"

  name                = "kv-${local.name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tenant_id           = data.azurerm_client_config.current.tenant_id
  deployer_object_id  = data.azurerm_client_config.current.object_id
  admin_object_ids    = var.key_vault_admin_object_ids
  purge_protection    = var.key_vault_purge_protection
  tags                = local.tags

  secrets = {
    "storage-connection-string" = module.storage.connection_string
    "dashboard-admin-password"  = random_password.dashboard_admin.result
  }
}

module "container_apps" {
  source = "./modules/container_apps"

  name_prefix                = local.name
  environment                = var.environment
  resource_group_name        = azurerm_resource_group.main.name
  location                   = azurerm_resource_group.main.location
  log_analytics_workspace_id = module.monitoring.workspace_id
  tags                       = local.tags

  image             = local.image
  registry_server   = data.azurerm_container_registry.acr.login_server
  registry_username = data.azurerm_container_registry.acr.admin_username
  registry_password = data.azurerm_container_registry.acr.admin_password

  # The values are read back from Key Vault, so Key Vault is the single
  # source of truth for the secrets the apps use.
  storage_connection_string = module.keyvault.secret_values["storage-connection-string"]
  dashboard_admin_password  = module.keyvault.secret_values["dashboard-admin-password"]

  pipeline_cron          = var.pipeline_cron
  pipeline_cpu           = var.pipeline_cpu
  train_model            = var.train_model
  max_train_rows         = var.max_train_rows
  dashboard_cpu          = var.dashboard_cpu
  dashboard_min_replicas = var.dashboard_min_replicas
  dashboard_max_replicas = var.dashboard_max_replicas
}
