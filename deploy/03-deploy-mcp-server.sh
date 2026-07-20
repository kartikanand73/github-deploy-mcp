#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/00-variables.sh"

echo "== 1. Build + push image via ACR Tasks (no local Docker needed) =="
az acr build \
  --registry "$ACR_NAME" \
  --image "github-deploy-mcp:latest" \
  "$SCRIPT_DIR/../server"

echo "== 2. Deploy to Container Apps =="
# External ingress, locked down in step 3 to only accept traffic from
# your gateway's IPs. If your Container Apps environment is VNet-peered
# with your gateway, use --ingress internal instead and skip step 3.
az containerapp create \
  --name "$MCP_APP_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --environment "$CAE_NAME" \
  --image "${ACR_NAME}.azurecr.io/github-deploy-mcp:latest" \
  --registry-server "${ACR_NAME}.azurecr.io" \
  --target-port 8000 \
  --ingress external \
  --min-replicas 1 --max-replicas 2 \
  --system-assigned \
  --secrets github-pat="$GITHUB_PAT" mcp-gateway-secret="$(openssl rand -hex 32)" \
  --env-vars \
      GITHUB_OWNER="$GITHUB_OWNER" \
      GITHUB_REPO="$GITHUB_REPO" \
      GITHUB_WORKFLOW_FILE="$GITHUB_WORKFLOW_FILE" \
      GITHUB_TOKEN=secretref:github-pat \
      MCP_GATEWAY_SHARED_SECRET=secretref:mcp-gateway-secret

ACR_ID=$(az acr show --name "$ACR_NAME" --query id -o tsv)
MCP_PRINCIPAL_ID=$(az containerapp show --name "$MCP_APP_NAME" \
  --resource-group "$RESOURCE_GROUP" --query identity.principalId -o tsv)
az role assignment create --assignee "$MCP_PRINCIPAL_ID" \
  --role AcrPull --scope "$ACR_ID" || true

echo "== 3. Lock ingress down to your gateway's outbound IPs only =="
GATEWAY_IPS=$(az apim show --name "$APIM_NAME" --resource-group "$APIM_RESOURCE_GROUP" \
  --query "publicIpAddresses" -o tsv)
RULE_NUM=100
for IP in $GATEWAY_IPS; do
  az containerapp ingress access-restriction set \
    --name "$MCP_APP_NAME" --resource-group "$RESOURCE_GROUP" \
    --rule-name "gateway-${RULE_NUM}" --ip-address "${IP}/32" \
    --action Allow --rule-priority "$RULE_NUM"
  RULE_NUM=$((RULE_NUM + 10))
done
az containerapp ingress access-restriction set \
  --name "$MCP_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --rule-name "deny-all" --ip-address "0.0.0.0/0" \
  --action Deny --rule-priority 65000

echo "== 4. Print values you'll need for the next script =="
FQDN=$(az containerapp show --name "$MCP_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --query properties.configuration.ingress.fqdn -o tsv)
SECRET=$(az containerapp secret show --name "$MCP_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --secret-name mcp-gateway-secret --query value -o tsv)

echo "MCP_APP_FQDN=$FQDN"
echo "MCP_GATEWAY_SHARED_SECRET=$SECRET"
echo ">> Paste both into 00-variables.sh (or your local override) before running 04-wire-apim.sh"
