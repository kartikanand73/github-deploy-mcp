# Architecture

## Why this exists

Deploy visibility and control are often locked behind tooling only
engineers can operate — a GitHub account, familiarity with Actions,
comfort reading failure logs. Anyone without that has to interrupt an
engineer and wait, even for a simple "is prod current" question.

This server exists to make GitHub Actions deploy operations reachable
through a natural-language agent, without weakening any existing
approval controls.

## Components

**`server/`** — the MCP server itself. A small always-on HTTP service
(FastMCP, streamable-http transport) that translates four tool calls
into GitHub REST API requests. Deployable as a container anywhere that
can run one — Azure Container Apps, any other container host, or bare
`python3 server.py` behind your own reverse proxy.

**`deploy/`** — scripts to stand this up behind an existing API gateway
(written for Azure API Management, adaptable to others): resource
group, container registry, Container Apps environment, the server
itself with IP-lock to the gateway, and the gateway route/policy wiring.

**`test/`** — a standalone script to verify a deployment end-to-end
against real data, independent of whatever agent framework you connect
it to.

**`examples/`** — a minimal example GitHub Actions workflow showing the
`workflow_dispatch` input shape the server expects.

## Security layers

1. **Shared secret** — the server rejects any request missing the
   correct `X-MCP-Gateway-Secret` header. Your gateway injects this on
   every forwarded request.
2. **IP allowlisting** — the deploy script locks the container's public
   ingress to only your gateway's outbound IPs.
3. **(Recommended, not scripted here)** — once you have a caller
   identity (an agent's app registration, a bot's managed identity),
   add token validation to the gateway policy and require an APIM
   subscription key, so the shared secret and IP lock aren't the only
   things standing between the internet and this service.

## Governance

The one property that matters most: **the agent can propose a deploy,
it cannot approve one.** `deploy_fabric_workspace` only ever calls
GitHub's `workflow_dispatch` endpoint — identical to a human clicking
"Run workflow" in GitHub's UI. If the target GitHub Environment has a
required reviewer configured, the run pauses regardless of who or what
triggered it, and stays paused until a human approves it in GitHub.

This was verified directly during development: a deploy triggered from
a live conversational agent completed successfully against a real
production environment, with the reviewer gate correctly enforced when
enabled.

## What was actually tested (reference build)

| Layer | Verified |
|---|---|
| Server, called directly | All 4 tools returned correct, real GitHub Actions data |
| Server, called through the gateway | Identical results — gateway added no distortion |
| Connected to an agent (Azure AI Foundry) | Agent correctly selected tools and summarized results accurately |
| Agent published to a chat surface (Microsoft Teams) | Multiple natural-language queries answered correctly, matched raw data |
| Real deploy trigger from a live conversation | Production-path deploy completed successfully |

## Known open items for hardening

These were deliberately left open in the reference build to save time
during initial testing — close them out before broader/production use:

1. **IP-lock the server** to your gateway's IPs (scripted in
   `deploy/03-deploy-mcp-server.sh`, but confirm it actually ran and the
   rules are in place).
2. **Require a subscription key** on the gateway route, scoped to a
   proper Product — the reference build left this open during testing.
3. **Add token validation** (e.g. `validate-azure-ad-token` in APIM) to
   the gateway policy once you have a caller identity to check against,
   so the route isn't relying on the shared secret alone.
4. **Confirm your production GitHub Environment's required-reviewer
   setting** is actually configured — this is the control that matters
   most, and it's easy to assume it's set without checking.

## Alternative front ends

The server itself is front-end agnostic — it was proven to work,
unmodified, through three different callers during development: a raw
test script, a direct gateway call, and an AI Foundry agent published
to Teams. Any MCP-compatible agent runtime can connect to it the same
way. A hand-rolled bot backend (Bot Framework SDK, custom container)
was also built and works, but a native MCP-aware agent platform (like
Azure AI Foundry's Agent Service) generally requires far less custom
code to reach the same result.
