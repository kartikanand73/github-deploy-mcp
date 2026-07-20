#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/00-variables.sh"

for v in MCP_APP_FQDN; do
  val="${!v}"
  if [[ -z "$val" ]]; then
    echo "ERROR: $v is not set in 00-variables.sh (printed at the end of script 03)."
    exit 1
  fi
done

echo "== 1. Create the github-deploy API on your existing gateway =="
az apim api create \
  --resource-group "$APIM_RESOURCE_GROUP" \
  --service-name "$APIM_NAME" \
  --api-id github-deploy \
  --path "mcp/github-deploy" \
  --display-name "GitHub Deploy MCP" \
  --service-url "https://${MCP_APP_FQDN}" \
  --protocols https \
  --subscription-required false   # tighten this once you've wired up a Product + subscription key

echo "== 2. Add the operations az apim api create leaves out =="
pip install --quiet requests
python3 "$SCRIPT_DIR/add_apim_operations.py" \
  --subscription "$AZURE_SUBSCRIPTION_ID" \
  --resource-group "$APIM_RESOURCE_GROUP" \
  --service-name "$APIM_NAME" \
  --api-id github-deploy

echo "== 3. Render and apply the policy =="
RENDERED=$(mktemp)
sed "s|{{mcp-gateway-shared-secret}}|${MCP_GATEWAY_SHARED_SECRET}|g" \
  "$SCRIPT_DIR/apim-policy.xml" > "$RENDERED"

python3 "$SCRIPT_DIR/apply_apim_policy.py" \
  --subscription "$AZURE_SUBSCRIPTION_ID" \
  --resource-group "$APIM_RESOURCE_GROUP" \
  --service-name "$APIM_NAME" \
  --api-id github-deploy \
  --policy-file "$RENDERED"
rm -f "$RENDERED"

echo ""
echo "Route live at: https://${APIM_HOSTNAME}/mcp/github-deploy/mcp"
echo ""
echo "Note: subscription-required is currently false (open route, still"
echo "protected by the shared-secret header). For production use, create"
echo "an APIM Product, add this API to it, set subscription-required true,"
echo "and add validate-azure-ad-token to the policy once you have a caller"
echo "identity (agent/bot app registration) to check against."
