terraform {
  required_providers {
    azurerm = {
      source = "hashicorp/azurerm"
    }
    # azapi is not a HashiCorp provider, so the module must say where it comes from.
    azapi = {
      source = "Azure/azapi"
    }
  }
}
