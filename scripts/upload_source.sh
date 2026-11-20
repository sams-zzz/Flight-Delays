#!/usr/bin/env bash
# Uploads the prepared data (data/source/) to the "source" container of one
# environment. The "source" container plays the role of the data provider.
# Nothing is processed yet: you choose which months to load from the
# dashboard's "Data & pipeline" page.
#
# Usage: bash scripts/upload_source.sh <dev|prod> [folder]
set -euo pipefail

ENVIRONMENT="${1:?usage: upload_source.sh <dev|prod> [folder]}"
FOLDER="${2:-data/source}"
RG="rg-flights-${ENVIRONMENT}"

SA="$(az storage account list -g "$RG" --query "[?starts_with(name, 'stflights')].name | [0]" -o tsv)"
if [ -z "$SA" ]; then
  echo "No storage account found in ${RG}. Has the pipeline deployed ${ENVIRONMENT} yet?" >&2
  exit 1
fi

echo ">> Uploading ${FOLDER} to ${SA}/source"
az storage blob upload-batch --account-name "$SA" --auth-mode key \
  --destination source --source "$FOLDER" --overwrite --output none
az storage blob list --account-name "$SA" --auth-mode key --container-name source \
  --query "[].{file:name, MB:to_string(properties.contentLength)}" -o table
echo ">> Done. Open the dashboard > 'Data & pipeline' to load months."
