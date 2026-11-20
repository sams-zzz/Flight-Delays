# Key Vault holds the project's secrets (chapter 7 / TP8).
# Access policies (not RBAC) are used on purpose: they take effect
# immediately, so the first deployment never waits for role propagation.
#
# Accepted tfsec findings (documented in the README, "Security choices"):
# - network ACL: the hosted pipeline agents have changing public IPs, so a
#   "deny by default" firewall would block the pipeline from writing secrets.
#   Access is still restricted by Microsoft Entra ID + access policies.
# - purge protection: enabled in prod (envs/prod.tfvars), disabled in dev so
#   dev can be destroyed and recreated freely.
#tfsec:ignore:azure-keyvault-specify-network-acl
#tfsec:ignore:azure-keyvault-no-purge
resource "azurerm_key_vault" "this" {
  name                       = var.name
  location                   = var.location
  resource_group_name        = var.resource_group_name
  tenant_id                  = var.tenant_id
  sku_name                   = "standard"
  soft_delete_retention_days = 7
  purge_protection_enabled   = var.purge_protection
  tags                       = var.tags

  # The identity running Terraform (the pipeline's service connection)
  access_policy {
    tenant_id          = var.tenant_id
    object_id          = var.deployer_object_id
    secret_permissions = ["Get", "List", "Set", "Delete", "Recover"]
  }

  # People allowed to read the secrets in the portal or with the CLI
  dynamic "access_policy" {
    for_each = toset(var.admin_object_ids)
    content {
      tenant_id          = var.tenant_id
      object_id          = access_policy.value
      secret_permissions = ["Get", "List"]
    }
  }
}

resource "azurerm_key_vault_secret" "this" {
  # The secret names are not sensitive, only their values are.
  for_each = nonsensitive(toset(keys(var.secrets)))

  name         = each.key
  value        = var.secrets[each.key]
  key_vault_id = azurerm_key_vault.this.id
  content_type = "text/plain"
}
