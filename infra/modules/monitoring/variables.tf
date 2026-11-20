variable "name" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "retention_days" {
  type    = number
  default = 30
}

variable "daily_quota_gb" {
  type    = number
  default = 0.5
}

variable "tags" {
  type    = map(string)
  default = {}
}
