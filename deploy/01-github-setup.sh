#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/00-variables.sh"

# Requires: gh CLI installed and authenticated (`gh auth login`) with
# admin rights on the target repo.
command -v gh >/dev/null || { echo "Install GitHub CLI first: https://cli.github.com"; exit 1; }

REPO="${GITHUB_OWNER}/${GITHUB_REPO}"

echo "== 1. Create a 'prod' GitHub Environment with required reviewer approval =="
# This is the human governance gate: even though this MCP server can
# trigger a workflow_dispatch run, the deploy job targeting "prod" will
# pause here until a designated reviewer approves it in GitHub.
REVIEWER_GITHUB_USERNAME="${REVIEWER_GITHUB_USERNAME:?Set REVIEWER_GITHUB_USERNAME before running this script}"
REVIEWER_ID=$(gh api "users/${REVIEWER_GITHUB_USERNAME}" --jq .id)

gh api --method PUT "repos/${REPO}/environments/prod" \
  -f wait_timer=0 \
  -F "reviewers[][type]=User" \
  -F "reviewers[][id]=${REVIEWER_ID}"

echo "== 2. Confirm the workflow file exists at .github/workflows/${GITHUB_WORKFLOW_FILE} =="
gh api "repos/${REPO}/contents/.github/workflows/${GITHUB_WORKFLOW_FILE}" >/dev/null \
  && echo "Found." \
  || echo "NOT FOUND -- add your own workflow_dispatch-triggered deploy workflow there before continuing. See examples/deploy.yml in this repo for a starting point."

echo ""
echo "GitHub setup complete."
