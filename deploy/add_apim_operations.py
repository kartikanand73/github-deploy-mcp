"""
Adds wildcard GET/POST/DELETE operations to the github-deploy API.

Why this exists: `az apim api create` only creates the API shell -- it
defines zero operations, so nothing matches any request path until you
add some. MCP's streamable-http transport needs GET, POST, and DELETE
all routed through, so this adds a wildcard operation for each.

This uses the ARM REST API directly via `az rest`-equivalent auth,
rather than `az apim api operation create`, because that CLI command's
availability/behavior has been inconsistent across az CLI versions in
practice -- this approach is more portable.

Usage:
    pip install requests
    python3 add_apim_operations.py \
        --subscription <sub-id> --resource-group <rg> \
        --service-name <apim-name> --api-id github-deploy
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
args = parser.parse_args()

token = subprocess.check_output(
    "az account get-access-token --query accessToken -o tsv",
    shell=True,
    text=True,
).strip()

headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

operations = [
    ("get-mcp", "GET", "GET mcp"),
    ("post-mcp", "POST", "POST mcp"),
    ("delete-mcp", "DELETE", "DELETE mcp"),
]

for op_id, method, display_name in operations:
    url = (
        f"https://management.azure.com/subscriptions/{args.subscription}"
        f"/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.ApiManagement/service/{args.service_name}"
        f"/apis/{args.api_id}/operations/{op_id}"
        f"?api-version=2022-08-01"
    )
    body = {
        "properties": {
            "displayName": display_name,
            "method": method,
            "urlTemplate": "/{*path}",
            "templateParameters": [
                {"name": "path", "type": "string", "required": True}
            ],
        }
    }
    resp = requests.put(url, headers=headers, data=json.dumps(body))
    print(f"{op_id}: {resp.status_code}")
    if resp.status_code not in (200, 201):
        print(resp.text)
