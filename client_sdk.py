"""
Same project as client.py, but using official Claude SDK MCP helpers.

The SDK runs the tool loop for you via tool_runner() + async_mcp_tool().

Requires:
    pip install "anthropic[mcp]"

Run:
    python client_sdk.py

Compare with client.py to see what the SDK automates.
"""

import asyncio
import os
import sys
from pathlib import Path

from anthropic import APIError, AsyncAnthropic
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

try:
    from anthropic.lib.tools.mcp import async_mcp_tool
except ImportError:
    print(
        "Missing MCP helpers. Install with:\n"
        '    pip install "anthropic[mcp]"',
        file=sys.stderr,
    )
    sys.exit(1)

PROJECT_DIR = Path(__file__).resolve().parent
load_dotenv(PROJECT_DIR / ".env")

DEFAULT_MODEL = "claude-sonnet-4-6"


def require_api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        print("Set ANTHROPIC_API_KEY in .env", file=sys.stderr)
        sys.exit(1)
    return key


def explain_api_error(exc: APIError) -> None:
    message = str(exc)
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error", {})
        if isinstance(err, dict) and err.get("message"):
            message = err["message"]
    print(f"\nAnthropic API error: {message}\n", file=sys.stderr)
    if "credit balance" in message.lower():
        print("Fix: https://console.anthropic.com/settings/billing", file=sys.stderr)


async def main() -> None:
    api_key = require_api_key()
    model = os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    user_message = os.environ.get(
        "USER_MESSAGE", "Say hello to Rajeev, then add 17 and 25 using your tools."
    )

    client = AsyncAnthropic(api_key=api_key)
    server_script = PROJECT_DIR / "server.py"
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server_script)],
        cwd=str(PROJECT_DIR),
    )

    print(f"Starting MCP server: {server_script}\n")

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as mcp_client:
            await mcp_client.initialize()

            tools_result = await mcp_client.list_tools()
            # SDK helper: wraps each MCP tool so tool_runner can call the server
            tools = [async_mcp_tool(t, mcp_client) for t in tools_result.tools]

            print("MCP tools (via SDK helpers):", [t.name for t in tools], "\n")

            try:
                runner = client.beta.messages.tool_runner(
                    model=model,
                    max_tokens=1024,
                    tools=tools,
                    messages=[{"role": "user", "content": user_message}],
                )
            except APIError as exc:
                explain_api_error(exc)
                return

            # SDK runs: Claude → tool_use → MCP → tool_result → Claude → ...
            async for message in runner:
                for block in message.content:
                    if hasattr(block, "text") and block.text:
                        print(f"Claude: {block.text}")
                print(f"(stop_reason={message.stop_reason})")

            print("\nDone — tool_runner handled the full agent loop.")


if __name__ == "__main__":
    asyncio.run(main())
