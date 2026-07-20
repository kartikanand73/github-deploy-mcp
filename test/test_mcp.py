"""
End-to-end test of a deployed github-deploy-mcp server. Calls the
read-only list_recent_runs and get_deploy_trends tools -- no side
effects, safe to run.

Usage:
    pip install mcp httpx
    python3 test_mcp.py --url https://your-endpoint/mcp --secret <your-shared-secret>
"""

import argparse
import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

parser = argparse.ArgumentParser()
parser.add_argument("--url", required=True, help="MCP endpoint, e.g. https://.../mcp or https://gateway/mcp/github-deploy/mcp")
parser.add_argument("--secret", default=None, help="X-MCP-Gateway-Secret value (omit if calling through a gateway that injects it)")
args = parser.parse_args()


async def main():
    headers = {"X-MCP-Gateway-Secret": args.secret} if args.secret else {}

    async with streamablehttp_client(args.url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = (await session.list_tools()).tools
            print(f"Connected. Server exposes {len(tools)} tools:")
            for t in tools:
                print(f"  - {t.name}")
            print()

            print("Calling list_recent_runs(limit=5)...")
            result = await session.call_tool("list_recent_runs", {"limit": 5})
            for block in result.content:
                if hasattr(block, "text"):
                    print(block.text)

            print()
            print("Calling get_deploy_trends(days=30)...")
            result = await session.call_tool("get_deploy_trends", {"days": 30})
            for block in result.content:
                if hasattr(block, "text"):
                    print(block.text)


if __name__ == "__main__":
    asyncio.run(main())
