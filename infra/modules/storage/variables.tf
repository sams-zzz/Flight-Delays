variable "name" {
  type        = string
  description = "Storage account name (3-24 lowercase letters and digits, globally unique)."
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "containers" {
  type        = list(string)
  description = "Blob containers to create."
}

variable "archive_retention_days" {
  type = number
}

variable "tags" {
  type    = map(string)
  default = {}
}
