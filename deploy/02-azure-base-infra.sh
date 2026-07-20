#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/00-variables.sh"

command -v az >/dev/null || { echo "Install Azure CLI first"; exit 1; }
az account set --subscription "$AZURE_SUBSCRIPTION_ID"

echo "== 1. Resource group (skip if it already exists) =="
az group create --name "$RESOURCE_GROUP" --location "$LOCATION"

echo "== 2. Azure Container Registry =="
az acr create --resource-group "$RESOURCE_GROUP" --name "$ACR_NAME" \
  --sku Basic --admin-enabled false

echo "== 3. Log Analytics workspace (Container Apps needs one) =="
az monitor log-analytics workspace create \
  --resource-group "$RESOURCE_GROUP" --workspace-name "$LOG_ANALYTICS_NAME"

LOG_ID=$(az monitor log-analytics workspace show \
  --resource-group "$RESOURCE_GROUP" --workspace-name "$LOG_ANALYTICS_NAME" \
  --query customerId -o tsv)
LOG_KEY=$(az monitor log-analytics workspace get-shared-keys \
  --resource-group "$RESOURCE_GROUP" --workspace-name "$LOG_ANALYTICS_NAME" \
  --query primarySharedKey -o tsv)

echo "== 4. Container Apps environment =="
az extension add --name containerapp --upgrade -y
az provider register --namespace Microsoft.App
az provider register --namespace Microsoft.OperationalInsights

az containerapp env create \
  --name "$CAE_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --location "$LOCATION" \
  --logs-workspace-id "$LOG_ID" \
  --logs-workspace-key "$LOG_KEY"

echo ""
echo "Base infra done: RG=$RESOURCE_GROUP  ACR=$ACR_NAME  CAE=$CAE_NAME"
