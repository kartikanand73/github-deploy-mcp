# github-deploy-mcp

An MCP server that lets an AI agent trigger, check on, and analyze
GitHub Actions deploy workflows — without giving the agent direct
GitHub credentials or bypassing your existing approval gates.

Originally built to let a conversational agent (Teams / Azure AI
Foundry, or any MCP-compatible client) answer questions like *"how have
deploys been going this month"* and trigger deploys in plain language,
while preserving GitHub's own human-approval controls on production
environments.

## Tools exposed

| Tool | Purpose |
|---|---|
| `deploy_fabric_workspace` | Triggers a `workflow_dispatch` run on your deploy workflow |
| `get_run_status` | Status + per-job detail for one run; flags if it's paused awaiting approval |
| `list_recent_runs` | Recent runs, most recent first, optional status filter |
| `get_deploy_trends` | Success rate, average duration, deploy frequency, and top failure point over a trailing window — analysis GitHub's own UI doesn't provide |

*(Tool name still says `deploy_fabric_workspace` from the project this was originally built for — it triggers whatever `workflow_dispatch` workflow you point it at, not anything Fabric-specific. Feel free to rename it in `server/server.py` for your use case.)*

## Governance model

This server never bypasses GitHub's own approval controls. Triggering
`workflow_dispatch` via the API behaves exactly like clicking **"Run
workflow"** in GitHub's UI. If your target GitHub Environment (e.g.
`prod`) has **required reviewers** configured, the run still pauses
before the deploy job executes — a human must approve it in GitHub. The
agent can propose and queue a deploy; it cannot approve one.

**Prerequisite:** set required reviewers on your production environment
(Settings → Environments → your environment → Deployment protection
rules) or this safety property doesn't hold.

## Architecture

```
Agent (Teams / Foundry / any MCP client)
    |
API Gateway (e.g. Azure APIM) -- auth, logging, single entry point
    |
github-deploy-mcp  (this repo, Container App or any HTTP host)
    |
GitHub Actions REST API
    |
your workflow_dispatch-triggered deploy workflow
```

See `docs/ARCHITECTURE.md` for the full write-up, including what was
tested and known open items for hardening before production use.

## Quick start (local)

```bash
cd server
pip install -r requirements.txt
cp .env.example .env   # fill in GITHUB_OWNER, GITHUB_REPO, GITHUB_WORKFLOW_FILE, GITHUB_TOKEN
python3 server.py      # serves on http://0.0.0.0:8000/mcp
```

Test it:

```bash
cd ../test
pip install mcp httpx
python3 test_mcp.py --url http://localhost:8000/mcp --secret <your MCP_GATEWAY_SHARED_SECRET, or omit if unset>
```

## Deploying behind a gateway

See `deploy/` for the full sequence — resource group, container
registry, Container Apps environment, the MCP server itself (with
IP-lock to your gateway baked in), and wiring it into an existing APIM
instance. Each script is numbered in run order; fill in
`00-variables.sh` first.

```
deploy/
  00-variables.sh          <- edit this first
  01-github-setup.sh       <- GitHub Environment + required reviewer
  02-azure-base-infra.sh   <- resource group, ACR, Container Apps env
  03-deploy-mcp-server.sh  <- build, deploy, IP-lock to your gateway
  04-wire-apim.sh          <- wire into an existing APIM gateway
```

## A gotcha worth knowing before you start

`az apim api create` creates an API shell with **zero operations
defined** — nothing matches any request path until you add some. And in
practice, `az apim api policy create` and `az apim subscription` are not
reliably available across az CLI versions. `deploy/04-wire-apim.sh`
works around both by using the ARM REST API directly
(`add_apim_operations.py`, `apply_apim_policy.py`) rather than depending
on CLI subcommands that may or may not exist in your installed version.

## Security notes

- The server enforces a shared secret (`X-MCP-Gateway-Secret`) on every
  request — anything without the correct value gets `403`. This is
  defense in depth on top of whatever network-level restriction you put
  in front of it.
- `deploy/03-deploy-mcp-server.sh` locks the container's public ingress
  down to your gateway's outbound IPs only. If your gateway is
  VNet-integrated with your Container Apps environment, use
  `--ingress internal` instead and skip that step entirely.
- Never commit a filled-in `00-variables.sh`, `.env`, or any file
  containing a real subscription ID, tenant ID, PAT, or shared secret.
  See `.gitignore`.

## License

MIT — see `LICENSE`.
