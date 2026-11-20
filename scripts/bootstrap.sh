#!/usr/bin/env bash
# ONE-TIME setup, run by ONE member of the group from their laptop (or Azure
# Cloud Shell) after `az login`. It creates what Terraform itself needs before
# it can run (same idea as TP4):
#   * a resource group "rg-flights-bootstrap"
#   * a storage account + "tfstate" container for the remote Terraform state
#   * an Azure Container Registry (ACR) to store the Docker image
# and registers the Azure resource providers the project uses.
#
# Usage: bash scripts/bootstrap.sh [location]      (default: denmarkeast)
set -euo pipefail

LOCATION="${1:-denmarkeast}"
RG="rg-flights-bootstrap"
SUFFIX="$(az account show --query id -o tsv | tr -d '-' | cut -c1-8)"
SA="tfstateflights${SUFFIX}"
ACR="acrflights${SUFFIX}"

echo ">> Subscription: $(az account show --query name -o tsv)"
echo ">> Registering resource providers (can take a few minutes the first time)"
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.KeyVault Microsoft.Storage Microsoft.ContainerRegistry; do
  az provider register --namespace "$ns" --wait --output none
  echo "   $ns registered"
done

# "Azure for Students" only allows a handful of regions (Azure Policy). Show
# them so a "RequestDisallowedByAzure" error is easy to fix.
ALLOWED="$(az policy assignment list \
  --query "[].parameters.listOfAllowedLocations.value[]" -o tsv 2>/dev/null | sort -u | tr '\n' ' ')"
if [ -n "$ALLOWED" ]; then
  echo ">> Regions allowed by your subscription policy: ${ALLOWED}"
  if ! grep -qw "$LOCATION" <<<"$ALLOWED"; then
    echo "!! '${LOCATION}' is not allowed. Re-run with one of them: bash scripts/bootstrap.sh <region>" >&2
    exit 1
  fi
fi

# A resource group's own location does not limit where its resources go, so
# if it already exists (e.g. from an earlier failed run) just reuse it.
if [ "$(az group exists -n "$RG")" = "true" ]; then
  echo ">> Resource group ${RG} already exists ($(az group show -n "$RG" --query location -o tsv)), reusing it"
else
  echo ">> Resource group ${RG} (${LOCATION})"
  az group create -n "$RG" -l "$LOCATION" --output none
fi

echo ">> Storage account ${SA} + container tfstate (remote state)"
az storage account create -g "$RG" -n "$SA" -l "$LOCATION" \
  --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 \
  --allow-blob-public-access false --output none
az storage container create --name tfstate --account-name "$SA" --auth-mode key --output none

echo ">> Container registry ${ACR} (Basic)"
az acr create -g "$RG" -n "$ACR" -l "$LOCATION" --sku Basic --admin-enabled true --output none

cat <<EOF

================================================================
Bootstrap done. Put these values in .azure-pipelines.yml:

  tfstateResourceGroup:  '${RG}'
  tfstateStorageAccount: '${SA}'
  acrName:               '${ACR}'
================================================================
EOF
