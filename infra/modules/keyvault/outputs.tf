output "name" {
  value = azurerm_key_vault.this.name
}

output "id" {
  value = azurerm_key_vault.this.id
}

output "secret_values" {
  description = "Secret values as stored in Key Vault (name => value)."
  value       = { for name, secret in azurerm_key_vault_secret.this : name => secret.value }
  sensitive   = true
}
