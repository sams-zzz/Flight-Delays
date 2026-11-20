# ---------------------------------------------------------------------------
# Every value here can be changed per environment in envs/<env>.tfvars.
# These are the "knobs" for the live demo: change one, push, and the CI/CD
# pipeline applies the change.
# ---------------------------------------------------------------------------

variable "environment" {
  description = "Environment name, also the Terraform workspace (dev, test or prod)."
  type        = string
  validation {
    condition     = contains(["dev", "test", "prod"], var.environment)
    error_message = "environment must be dev, test or prod."
  }
}

variable "location" {
  description = "Azure region. Must be allowed by your subscription (Azure for Students restricts regions)."
  type        = string
  default     = "francecentral"
}

variable "tags" {
  description = "Extra tags added to every resource."
  type        = map(string)
  default     = {}
}

# ---- Container image (built and pushed by the pipeline) --------------------

variable "acr_name" {
  description = "Name of the shared Azure Container Registry created by scripts/bootstrap.sh."
  type        = string
}

variable "acr_resource_group" {
  description = "Resource group of the container registry (the bootstrap resource group)."
  type        = string
}

variable "image_tag" {
  description = "Tag of the image to deploy. The pipeline passes the build number."
  type        = string
  default     = "latest"
}

# ---- Storage ----------------------------------------------------------------

variable "archive_retention_days" {
  description = "Raw files are deleted from the 'archive' container after this many days (lifecycle rule)."
  type        = number
  default     = 30
  validation {
    condition     = var.archive_retention_days >= 1 && var.archive_retention_days <= 365
    error_message = "archive_retention_days must be between 1 and 365."
  }
}

# ---- Monitoring -------------------------------------------------------------

variable "log_retention_days" {
  description = "How long container logs are kept in Log Analytics (30 minimum)."
  type        = number
  default     = 30
}

variable "log_daily_quota_gb" {
  description = "Daily ingestion cap for Log Analytics, protects the student budget. -1 = no cap."
  type        = number
  default     = 0.5
}

# ---- Pipeline job -----------------------------------------------------------

variable "pipeline_cron" {
  description = "When the pipeline job runs (cron, UTC). It exits in seconds when nothing is new."
  type        = string
  default     = "*/10 * * * *"
}

variable "pipeline_cpu" {
  description = "vCPU for the pipeline job. Memory is set automatically to 2 GiB per vCPU."
  type        = number
  default     = 1
  validation {
    condition     = contains([0.5, 1, 1.5, 2], var.pipeline_cpu)
    error_message = "pipeline_cpu must be 0.5, 1, 1.5 or 2."
  }
}

variable "train_model" {
  description = "Retrain the delay prediction model after each new month is loaded."
  type        = bool
  default     = true
}

variable "max_train_rows" {
  description = "Maximum number of flights sampled to train the model (keeps the job fast)."
  type        = number
  default     = 300000
}

# ---- Dashboard --------------------------------------------------------------

variable "dashboard_cpu" {
  description = "vCPU for the dashboard. Memory is set automatically to 2 GiB per vCPU."
  type        = number
  default     = 0.5
  validation {
    condition     = contains([0.5, 1, 1.5, 2], var.dashboard_cpu)
    error_message = "dashboard_cpu must be 0.5, 1, 1.5 or 2."
  }
}

variable "dashboard_min_replicas" {
  description = "0 = scales to zero when nobody uses it (cheapest, ~15 s cold start). 1 = always on."
  type        = number
  default     = 0
}

variable "dashboard_max_replicas" {
  description = "Maximum number of dashboard instances under load."
  type        = number
  default     = 1
}

# ---- Key Vault --------------------------------------------------------------

variable "key_vault_purge_protection" {
  description = "Purge protection: a deleted vault cannot be purged before its retention period ends."
  type        = bool
  default     = false
}

variable "key_vault_admin_object_ids" {
  description = "Object IDs of people allowed to read the secrets (e.g. your own: az ad signed-in-user show --query id -o tsv)."
  type        = list(string)
  default     = []
}
