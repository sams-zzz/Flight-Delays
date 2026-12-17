# Offline tests: plan the whole infrastructure with fake ("mock") Azure
# providers. No Azure account or credentials are needed.
# Run from infra/:  terraform init -backend=false && terraform test

mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = {
      tenant_id = "00000000-0000-0000-0000-000000000000"
      object_id = "11111111-1111-1111-1111-111111111111"
    }
  }
  mock_data "azurerm_container_registry" {
    defaults = {
      login_server   = "acrflightstest.azurecr.io"
      admin_username = "acrflightstest"
      admin_password = "fake-password"
    }
  }
  mock_resource "azurerm_key_vault" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.KeyVault/vaults/kv"
    }
  }
  mock_resource "azurerm_storage_account" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.Storage/storageAccounts/st"
    }
  }
  mock_resource "azurerm_log_analytics_workspace" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.OperationalInsights/workspaces/log"
    }
  }
  mock_resource "azurerm_container_app_environment" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.App/managedEnvironments/cae"
    }
  }
}

mock_provider "azapi" {}

mock_provider "random" {}

variables {
  acr_name           = "acrflightstest"
  acr_resource_group = "rg-flights-bootstrap"
  image_tag          = "42"
}

run "dev_plan" {
  command = plan

  variables {
    environment            = "dev"
    pipeline_cpu           = 1
    archive_retention_days = 7
  }

  assert {
    condition     = azurerm_resource_group.main.name == "rg-flights-dev"
    error_message = "unexpected resource group name"
  }
  assert {
    condition     = local.image == "acrflightstest.azurecr.io/flights:42"
    error_message = "image reference is wrong"
  }
  assert {
    condition     = module.container_apps.job_name == "caj-flights-dev-pipeline"
    error_message = "unexpected job name"
  }
}

run "prod_plan" {
  command = plan

  variables {
    environment                = "prod"
    pipeline_cpu               = 2
    key_vault_purge_protection = true
  }

  assert {
    condition     = azurerm_resource_group.main.name == "rg-flights-prod"
    error_message = "unexpected resource group name"
  }
}

run "rejects_invalid_cpu" {
  command = plan

  variables {
    environment  = "dev"
    pipeline_cpu = 3
  }

  expect_failures = [var.pipeline_cpu]
}

run "rejects_unknown_environment" {
  command = plan

  variables {
    environment = "staging"
  }

  expect_failures = [var.environment]
}
