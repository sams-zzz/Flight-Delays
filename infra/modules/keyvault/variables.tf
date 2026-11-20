variable "name" {
  type        = string
  description = "Key Vault name (3-24 characters, globally unique)."
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "tenant_id" {
  type = string
}

variable "deployer_object_id" {
  type        = string
  description = "Object ID of the identity running Terraform."
}

variable "admin_object_ids" {
  type    = list(string)
  default = []
}

variable "purge_protection" {
  type    = bool
  default = false
}

variable "secrets" {
  type        = map(string)
  description = "Secrets to store: name => value."
  sensitive   = true
}

variable "tags" {
  type    = map(string)
  default = {}
}
