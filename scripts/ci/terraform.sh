#!/usr/bin/env bash
# Runs Terraform for one environment. Called by .azure-pipelines.yml inside an
# AzureCLI@2 task (addSpnToEnvironment: true), which gives us the identity of
# the Azure DevOps service connection.
#
# Usage: bash scripts/ci/terraform.sh <plan|apply|destroy> <dev|prod> <image_tag>
# Needs these environment variables (set in .azure-pipelines.yml):
#   TFSTATE_RG, TFSTATE_SA, ACR_NAME
#
# It also works from a laptop after `az login` (fallback when the pipeline
# can't run yet), e.g.:
#   TFSTATE_RG=rg-flights-bootstrap TFSTATE_SA=<...> ACR_NAME=<...> \
#     bash scripts/ci/terraform.sh apply dev latest
: "${TFSTATE_RG:?TFSTATE_RG is not set}" "${TFSTATE_SA:?TFSTATE_SA is not set}" "${ACR_NAME:?ACR_NAME is not set}"
set -euo pipefail

ACTION="$1"
ENVIRONMENT="$2"
IMAGE_TAG="${3:-latest}"

# ---- Authentication: reuse the service connection's identity ----------------
# servicePrincipalId, tenantId and servicePrincipalKey/idToken are injected by
# the AzureCLI@2 task when addSpnToEnvironment is true.
ARM_SUBSCRIPTION_ID="$(az account show --query id -o tsv)"
export ARM_SUBSCRIPTION_ID
if [ -z "${servicePrincipalId:-}" ]; then
  # Not in the pipeline: use your own `az login` session (fallback, see README)
  echo ">> No service connection found: using your Azure CLI login"
else
  # shellcheck disable=SC2154
  export ARM_CLIENT_ID="${servicePrincipalId}"
  # shellcheck disable=SC2154
  export ARM_TENANT_ID="${tenantId}"
  if [ -n "${servicePrincipalKey:-}" ]; then
    # Service connection with a client secret
    export ARM_CLIENT_SECRET="${servicePrincipalKey}"
  else
    # Service connection with workload identity federation (the default today)
    export ARM_USE_OIDC=true
    # shellcheck disable=SC2154
    export ARM_OIDC_TOKEN="${idToken}"
  fi
fi

cd "$(dirname "$0")/../../infra"

# ---- Init with the remote state (TP4) ---------------------------------------
terraform init -input=false \
  -backend-config="resource_group_name=${TFSTATE_RG}" \
  -backend-config="storage_account_name=${TFSTATE_SA}" \
  -backend-config="container_name=tfstate" \
  -backend-config="key=flights.tfstate"

# One workspace (= one isolated state) per environment (TP7)
terraform workspace select "${ENVIRONMENT}" || terraform workspace new "${ENVIRONMENT}"
terraform validate

ARGS=(
  -input=false
  -var-file="envs/${ENVIRONMENT}.tfvars"
  -var="image_tag=${IMAGE_TAG}"
  -var="acr_name=${ACR_NAME}"
  -var="acr_resource_group=${TFSTATE_RG}"
)

case "${ACTION}" in
  plan)
    terraform plan "${ARGS[@]}" -out=tfplan
    ;;
  apply)
    terraform apply -auto-approve "${ARGS[@]}"
    echo "================ OUTPUTS (${ENVIRONMENT}) ================"
    terraform output
    ;;
  destroy)
    terraform destroy -auto-approve "${ARGS[@]}"
    ;;
  *)
    echo "Unknown action: ${ACTION} (expected plan, apply or destroy)" >&2
    exit 1
    ;;
esac
