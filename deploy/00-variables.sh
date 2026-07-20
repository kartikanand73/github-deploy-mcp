#!/usr/bin/env bash
# Central config every deploy script sources. Copy this file to
# 00-variables.local.sh, fill in every <PLACEHOLDER>, and source that
# instead -- keep the local file out of version control (see .gitignore).

# --- GitHub ---
GITHUB_OWNER="<your-github-org-or-username>"
GITHUB_REPO="<your-repo-name>"
GITHUB_WORKFLOW_FILE="deploy.yml"
GITHUB_PAT="<PLACEHOLDER-fine-grained-PAT-Actions-Read-and-write>"

# --- Azure basics ---
AZURE_SUBSCRIPTION_ID="<PLACEHOLDER-subscription-id>"       # az account show --query id -o tsv
RESOURCE_GROUP="<PLACEHOLDER-resource-group>"
LOCATION="eastus2"

# --- Container Apps ---
ACR_NAME="<PLACEHOLDER-globally-unique-acr-name>"           # lowercase, no dashes
CAE_NAME="<PLACEHOLDER-container-apps-environment-name>"
LOG_ANALYTICS_NAME="<PLACEHOLDER-log-analytics-workspace-name>"
MCP_APP_NAME="github-deploy-mcp"
MCP_APP_FQDN=""                                              # filled in after deploy (script 03 prints it)

# --- APIM (existing gateway you're wiring this into) ---
APIM_NAME="<PLACEHOLDER-existing-apim-name>"
APIM_HOSTNAME="<PLACEHOLDER-apim-name>.azure-api.net"
APIM_RESOURCE_GROUP="<PLACEHOLDER-rg-that-contains-your-apim>"

echo "Loaded github-deploy-mcp variables. Fill in every <PLACEHOLDER> above before running the other scripts."
