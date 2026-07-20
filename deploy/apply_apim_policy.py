"""
Applies the github-deploy API policy via the ARM REST API directly.

Why this exists: `az apim api policy create` is not available/reliable
across all az CLI versions in practice. This is a more portable path
that only depends on `az account get-access-token`, which is stable.

Usage:
    pip install requests
    python3 apply_apim_policy.py \
        --subscription <sub-id> --resource-group <rg> \
        --service-name <apim-name> --api-id github-deploy \
        --policy-file apim-policy.rendered.xml
"""

import argparse
import json
import subprocess

import requests

parser = argparse.ArgumentParser()
parser.add_argument("--subscription", required=True)
parser.add_argument("--resource-group", required=True)
parser.add_argument("--service-name", required=True)
parser.add_argument("--api-id", default="github-deploy")
parser.add_argument("--policy-file", required=True)
args = parser.parse_args()

token = subprocess.check_output(
    "az account get-access-token --query accessToken -o tsv",
    shell=True,
    text=True,
).strip()

with open(args.policy_file, "r", encoding="utf-8") as f:
    policy_xml = f.read()

url = (
    f"https://management.azure.com/subscriptions/{args.subscription}"
    f"/resourceGroups/{args.resource_group}"
    f"/providers/Microsoft.ApiManagement/service/{args.service_name}"
    f"/apis/{args.api_id}/policies/policy"
    f"?api-version=2022-08-01"
)

body = {"properties": {"format": "rawxml", "value": policy_xml}}

resp = requests.put(
    url,
    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    data=json.dumps(body),
)

print("Status:", resp.status_code)
print(resp.text)
