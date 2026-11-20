#!/usr/bin/env bash
# Installs Terraform (same way as TP2) and tfsec on the pipeline agent.
# Usage: bash scripts/ci/install_tools.sh <terraform_version>
set -euo pipefail

TF_VERSION="${1:-1.13.3}"
TFSEC_VERSION="1.28.11"

if ! terraform version 2>/dev/null | grep -q "v${TF_VERSION}"; then
  echo "Installing Terraform ${TF_VERSION}"
  curl -sSLo /tmp/terraform.zip "https://releases.hashicorp.com/terraform/${TF_VERSION}/terraform_${TF_VERSION}_linux_amd64.zip"
  unzip -o -q /tmp/terraform.zip -d /tmp/terraform-bin
  sudo mv /tmp/terraform-bin/terraform /usr/local/bin/terraform
fi
terraform version

if ! command -v tfsec >/dev/null; then
  echo "Installing tfsec ${TFSEC_VERSION}"
  curl -sSLo /tmp/tfsec "https://github.com/aquasecurity/tfsec/releases/download/v${TFSEC_VERSION}/tfsec-linux-amd64"
  chmod +x /tmp/tfsec
  sudo mv /tmp/tfsec /usr/local/bin/tfsec
fi
tfsec --version
