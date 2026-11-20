variable "name_prefix" {
  type = string
}

variable "environment" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "log_analytics_workspace_id" {
  type = string
}

variable "image" {
  type        = string
  description = "Full image reference, e.g. myacr.azurecr.io/flights:123"
}

variable "registry_server" {
  type = string
}

variable "registry_username" {
  type = string
}

variable "registry_password" {
  type      = string
  sensitive = true
}

variable "storage_connection_string" {
  type      = string
  sensitive = true
}

variable "dashboard_admin_password" {
  type      = string
  sensitive = true
}

variable "pipeline_cron" {
  type = string
}

variable "pipeline_cpu" {
  type = number
}

variable "train_model" {
  type = bool
}

variable "max_train_rows" {
  type = number
}

variable "dashboard_cpu" {
  type = number
}

variable "dashboard_min_replicas" {
  type = number
}

variable "dashboard_max_replicas" {
  type = number
}

variable "tags" {
  type    = map(string)
  default = {}
}
