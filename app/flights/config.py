"""All runtime settings come from environment variables.

On Azure, Terraform sets these variables on the Container App and the
Container Apps Job. Locally, docker-compose.yml (or your shell) sets them.
"""
import os

# Where the data lives: "local" (a folder on disk) or "azure" (Blob Storage)
STORAGE_MODE = os.getenv("STORAGE_MODE", "local")
LOCAL_STORAGE_ROOT = os.getenv("LOCAL_STORAGE_ROOT", "./local_storage")
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")

# Storage containers (they are created by Terraform on Azure)
SOURCE = "source"     # the "data provider": monthly raw files + reference tables
LANDING = "landing"   # files waiting to be processed (dropping a file here = ingestion)
ARCHIVE = "archive"   # raw files after processing (deleted after N days by a lifecycle rule)
SILVER = "silver"     # cleaned data, one Parquet file per month
GOLD = "gold"         # aggregated tables, model and pipeline status for the dashboard

# Pipeline behaviour
TRAIN_MODEL = os.getenv("TRAIN_MODEL", "true").lower() == "true"
MAX_TRAIN_ROWS = int(os.getenv("MAX_TRAIN_ROWS", "300000"))
DELAY_THRESHOLD_MINUTES = 15  # US DOT definition: a flight is "late" if it arrives 15+ min late

# Dashboard
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")  # protects the "Data" page; empty = no password
PIPELINE_SCHEDULE = os.getenv("PIPELINE_SCHEDULE", "manual")  # shown on the Data page
ENVIRONMENT = os.getenv("ENVIRONMENT", "local")
