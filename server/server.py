"""
github-deploy-mcp
------------------
MCP server exposing the Fabric CI/CD GitHub Actions workflow as agent-callable
tools: trigger a deploy, check a run's status, list recent runs, and
summarize deploy history/trends (success rate, avg duration, common failures).

This does NOT bypass GitHub Environment protection rules. Triggering a
workflow_dispatch run via the API behaves identically to clicking
"Run workflow" in the GitHub UI -- if the target environment (e.g. "prod")
has required reviewers configured, the run will still pause at the
deploy job and wait for a human to approve it in GitHub before that job
executes. The agent can propose/trigger; it cannot approve.

Auth: a GitHub fine-grained PAT scoped to "Actions: Read and write" on this
repo only. Never hardcode it -- set GITHUB_TOKEN as an environment variable
(or pull it from a secret store) before launching this server.
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from mcp.server.fastmcp import FastMCP

# --- Configuration (all via environment variables, nothing hardcoded) -----

GITHUB_OWNER = os.environ["GITHUB_OWNER"]        # e.g. "your-github-username"
GITHUB_REPO = os.environ["GITHUB_REPO"]           # e.g. "fabric-cicd-pipeline"
GITHUB_WORKFLOW_FILE = os.environ["GITHUB_WORKFLOW_FILE"]  # e.g. "deploy-to-fabric.yml"
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]         # fine-grained PAT, Actions: Read/write
API_VERSION = "2022-11-28"

BASE_URL = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}"
WORKFLOW_URL = f"{BASE_URL}/actions/workflows/{GITHUB_WORKFLOW_FILE}"


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
    }


# host/port must be set on the constructor -- run() only takes transport.
# PORT is provided by the hosting platform (Azure Container Apps / App
# Service both set it); default to 8000 for local testing.
mcp = FastMCP(
    "github-deploy",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", 8000)),
    stateless_http=True,  # each request independent -- fine for tool calls, no session pinning needed
)


@mcp.tool()
async def deploy_fabric_workspace(
    target_env: str = "prod",
    ref: str = "main",
    items_in_scope: str = "all",
) -> dict[str, Any]:
    """
    Trigger the Fabric CI/CD GitHub Actions workflow (dev -> target_env).

    Publishes the Git-synced Fabric items (Lakehouse, Warehouse, Notebook,
    SemanticModel) from the given ref to the target Fabric workspace via
    fabric-cicd, then runs the post-deploy notebook/DDL step.

    IMPORTANT: If the target GitHub Environment (e.g. "prod") has required
    reviewers configured, this call only QUEUES the run -- the deploy job
    will pause and wait for a human to approve it in GitHub before it
    executes. This tool cannot approve runs itself.

    Args:
        target_env: Target environment name. Must match a GitHub Environment
            (e.g. "prod") and a value accepted by the workflow's
            `target_env` input.
        ref: Git branch/tag to run the workflow from.
        items_in_scope: "all" to deploy every supported Fabric item type,
            or a JSON array string to restrict scope, e.g. '["Notebook"]'.
    """
    payload = {
        "ref": ref,
        "inputs": {"target_env": target_env, "items_in_scope": items_in_scope},
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{WORKFLOW_URL}/dispatches", headers=_headers(), json=payload)
        if resp.status_code != 204:
            return {"queued": False, "status_code": resp.status_code, "error": resp.text}

    # workflow_dispatch doesn't return a run id directly -- poll the most
    # recent run on this ref/workflow to hand back an id for status checks.
    latest = await _latest_run_for_ref(ref)
    return {
        "queued": True,
        "target_env": target_env,
        "ref": ref,
        "note": (
            "Run queued. If the target environment requires approval, it "
            "will pause before the deploy job runs -- a human must approve "
            "in GitHub. This tool cannot approve runs."
        ),
        "likely_run": latest,
    }


async def _latest_run_for_ref(ref: str) -> Optional[dict[str, Any]]:
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{WORKFLOW_URL}/runs",
            headers=_headers(),
            params={"branch": ref, "per_page": 1},
        )
        if resp.status_code != 200:
            return None
        runs = resp.json().get("workflow_runs", [])
        return _summarize_run(runs[0]) if runs else None


def _summarize_run(run: dict[str, Any]) -> dict[str, Any]:
    created = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
    updated = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
    duration_s = (updated - created).total_seconds() if run.get("status") == "completed" else None
    return {
        "run_id": run["id"],
        "status": run["status"],           # queued | in_progress | completed
        "conclusion": run.get("conclusion"),  # success | failure | cancelled | None
        "ref": run["head_branch"],
        "event": run["event"],
        "created_at": run["created_at"],
        "duration_seconds": duration_s,
        "html_url": run["html_url"],
        "actor": run.get("actor", {}).get("login"),
    }


@mcp.tool()
async def get_run_status(run_id: int) -> dict[str, Any]:
    """
    Get the status/conclusion of a specific deploy workflow run.

    Args:
        run_id: The GitHub Actions run ID (returned by deploy_fabric_workspace
            or list_recent_runs).
    """
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{BASE_URL}/actions/runs/{run_id}", headers=_headers())
        if resp.status_code != 200:
            return {"error": resp.text, "status_code": resp.status_code}
        run = resp.json()

        jobs_resp = await client.get(f"{BASE_URL}/actions/runs/{run_id}/jobs", headers=_headers())
        jobs = jobs_resp.json().get("jobs", []) if jobs_resp.status_code == 200 else []

    summary = _summarize_run(run)
    summary["jobs"] = [
        {
            "name": j["name"],
            "status": j["status"],
            "conclusion": j.get("conclusion"),
            "started_at": j.get("started_at"),
            "completed_at": j.get("completed_at"),
        }
        for j in jobs
    ]
    # Flag if a job is waiting on environment approval
    summary["awaiting_approval"] = any(
        j["status"] == "waiting" for j in jobs
    )
    return summary


@mcp.tool()
async def list_recent_runs(limit: int = 10, status: Optional[str] = None) -> dict[str, Any]:
    """
    List recent deploy workflow runs, most recent first.

    Args:
        limit: Max number of runs to return (default 10, max 100).
        status: Optional filter -- "completed", "in_progress", "queued",
            or a conclusion like "success" / "failure".
    """
    params: dict[str, Any] = {"per_page": min(limit, 100)}
    if status in {"completed", "in_progress", "queued"}:
        params["status"] = status

    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{WORKFLOW_URL}/runs", headers=_headers(), params=params)
        if resp.status_code != 200:
            return {"error": resp.text, "status_code": resp.status_code}
        runs = resp.json().get("workflow_runs", [])

    summaries = [_summarize_run(r) for r in runs]
    if status and status not in {"completed", "in_progress", "queued"}:
        summaries = [s for s in summaries if s["conclusion"] == status]
    return {"count": len(summaries), "runs": summaries}


@mcp.tool()
async def get_deploy_trends(days: int = 30) -> dict[str, Any]:
    """
    Summarize deploy history over a trailing window: success rate, average
    duration, most common failure points, and deploy frequency. Use this
    for questions like "how have deploys been going lately" or
    "what's our failure rate this month".

    Args:
        days: Trailing window size in days (default 30).
    """
    since = datetime.now(timezone.utc) - timedelta(days=days)
    all_runs: list[dict[str, Any]] = []
    page = 1

    async with httpx.AsyncClient() as client:
        while True:
            resp = await client.get(
                f"{WORKFLOW_URL}/runs",
                headers=_headers(),
                params={"per_page": 100, "page": page, "status": "completed"},
            )
            if resp.status_code != 200:
                return {"error": resp.text, "status_code": resp.status_code}
            batch = resp.json().get("workflow_runs", [])
            if not batch:
                break
            in_window = [r for r in batch if datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) >= since]
            all_runs.extend(in_window)
            oldest = datetime.fromisoformat(batch[-1]["created_at"].replace("Z", "+00:00"))
            if oldest < since or len(batch) < 100:
                break
            page += 1

    if not all_runs:
        return {"days": days, "total_runs": 0, "message": "No completed runs in this window."}

    summaries = [_summarize_run(r) for r in all_runs]
    total = len(summaries)
    succeeded = sum(1 for s in summaries if s["conclusion"] == "success")
    failed = [s for s in summaries if s["conclusion"] == "failure"]
    durations = [s["duration_seconds"] for s in summaries if s["duration_seconds"] is not None]

    # Bucket failures by which job most often failed (needs per-run job lookup;
    # keep this light -- only inspect failed runs to limit API calls)
    failure_job_counts: dict[str, int] = {}
    async with httpx.AsyncClient() as client:
        for f in failed[:20]:  # cap to avoid rate-limit blowups on noisy windows
            jr = await client.get(f"{BASE_URL}/actions/runs/{f['run_id']}/jobs", headers=_headers())
            if jr.status_code == 200:
                for j in jr.json().get("jobs", []):
                    if j.get("conclusion") == "failure":
                        failure_job_counts[j["name"]] = failure_job_counts.get(j["name"], 0) + 1

    return {
        "days": days,
        "total_runs": total,
        "succeeded": succeeded,
        "failed": len(failed),
        "success_rate_pct": round(100 * succeeded / total, 1) if total else None,
        "avg_duration_seconds": round(sum(durations) / len(durations), 1) if durations else None,
        "deploys_per_week": round(total / (days / 7), 1) if days else None,
        "top_failure_points": sorted(failure_job_counts.items(), key=lambda kv: -kv[1]),
        "most_recent_failure": failed[0] if failed else None,
    }


# --- Shared-secret gate ----------------------------------------------------
# Defense in depth on top of the Container Apps IP allowlist (only APIM's
# IPs reach this at all): APIM's inbound policy injects
# X-MCP-Gateway-Secret on every forwarded request; anything without the
# correct value is rejected before it reaches the MCP handler. This means
# even a request that somehow reaches this container's public FQDN
# directly (e.g. IP spoofing, misconfigured allowlist) still gets refused.

MCP_GATEWAY_SHARED_SECRET = os.environ.get("MCP_GATEWAY_SHARED_SECRET")


class SharedSecretMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = dict(scope.get("headers", []))
        provided = headers.get(b"x-mcp-gateway-secret", b"").decode()

        if not MCP_GATEWAY_SHARED_SECRET or provided != MCP_GATEWAY_SHARED_SECRET:
            body = b'{"error": "forbidden"}'
            await send({
                "type": "http.response.start",
                "status": 403,
                "headers": [(b"content-type", b"application/json")],
            })
            await send({"type": "http.response.body", "body": body})
            return

        await self.app(scope, receive, send)


if __name__ == "__main__":
    import uvicorn

    app = SharedSecretMiddleware(mcp.streamable_http_app())
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
