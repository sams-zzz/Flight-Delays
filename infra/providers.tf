provider "azurerm" {
  # The subscription comes from the ARM_SUBSCRIPTION_ID environment variable
  # (set by scripts/ci/terraform.sh in the pipeline).

  # Resource providers are registered once by scripts/bootstrap.sh.
  # Turning off automatic registration avoids permission errors on
  # Azure for Students subscriptions.
  resource_provider_registrations = "none"

  features {
    key_vault {
      # On destroy, leave the vault "soft-deleted" instead of purging it.
      # This is required when purge protection is on (prod), and harmless
      # otherwise: every new vault gets a new random suffix anyway.
      purge_soft_delete_on_destroy          = false
      purge_soft_deleted_secrets_on_destroy = false
    }
    resource_group {
      # Lets "terraform destroy" remove the resource group even if Azure
      # added resources to it by itself.
      prevent_deletion_if_contains_resources = false
    }
  }
}

provider "azapi" {
  # Same login as azurerm: it reads the ARM_* environment variables set by
  # scripts/ci/terraform.sh, or your `az login` session on a laptop.
  skip_provider_registration = true
}
