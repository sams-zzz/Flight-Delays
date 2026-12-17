terraform {
  required_version = ">= 1.6.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.40"
    }
    # Used for the few Azure settings azurerm cannot set yet
    # (Container Apps environment mode, see modules/container_apps).
    azapi = {
      source  = "Azure/azapi"
      version = "~> 2.4"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Remote state in Azure Blob Storage (chapter 3 / TP4).
  # The values (resource group, storage account, container, key) are passed
  # by scripts/ci/terraform.sh with -backend-config, so nothing is hard-coded.
  # One state per environment thanks to Terraform workspaces (dev, prod).
  backend "azurerm" {}
}
