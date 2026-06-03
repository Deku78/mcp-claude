"""
MCP client: connects to your local MCP server and lets Claude call its tools.

Run from this folder:
    python client.py
"""

import asyncio
import os
import sys
from pathlib import Path

from anthropic import Anthropic, APIError
from anthropic.types import ToolUseBlock
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import CallToolResult, ListToolsResult, TextContent

PROJECT_DIR = Path(__file__).resolve().parent
load_dotenv(PROJECT_DIR / ".env")

DEFAULT_MODEL = "claude-sonnet-4-6"


def require_api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        print(
            "Missing ANTHROPIC_API_KEY.\n"
            "1. Copy .env.example to .env\n"
            "2. Paste your key from https://console.anthropic.com/\n"
            "3. Revoke any key that was ever committed to source code.",
            file=sys.stderr,
        )
        sys.exit(1)
    return key


def mcp_tools_for_claude(list_tools_result: ListToolsResult) -> list[dict]:
    """
    MCP and Claude use different shapes for 'tools'.
    MCP returns tools from list_tools(); Claude expects name + description + input_schema.
    """
    return [
        {
            "name": tool.name,
            "description": tool.description or f"Tool: {tool.name}",
            "input_schema": tool.inputSchema,
        }
        for tool in list_tools_result.tools
    ]


def tool_result_text(result: CallToolResult) -> str:
    """Turn MCP call_tool() output into plain text for Claude."""
    parts: list[str] = []
    for block in result.content:
        if isinstance(block, TextContent):
            parts.append(block.text)
        else:
            parts.append(str(block))
    if result.isError:
        return f"Tool error: {' '.join(parts) or 'unknown error'}"
    return "\n".join(parts) if parts else "(empty tool result)"


def explain_api_error(exc: APIError) -> None:
    """Print a clear message instead of a nested ExceptionGroup traceback."""
    message = str(exc)
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error", {})
        if isinstance(err, dict) and err.get("message"):
            message = err["message"]

    print(f"\nAnthropic API error: {message}\n", file=sys.stderr)

    lower = message.lower()
    if "credit balance" in lower or "billing" in lower or "purchase credits" in lower:
        print(
            "Your MCP server is fine — Claude could not be called.\n"
            "Fix: open https://console.anthropic.com/settings/billing\n"
            "     add credits or upgrade your plan, then run client.py again.",
            file=sys.stderr,
        )
    elif "invalid x-api-key" in lower or "authentication" in lower:
        print(
            "Fix: set a valid ANTHROPIC_API_KEY in your .env file.",
            file=sys.stderr,
        )
    elif "model" in lower and ("not found" in lower or "deprecated" in lower):
        print(
            f"Fix: set ANTHROPIC_MODEL in .env (current default: {DEFAULT_MODEL}).\n"
            "     See https://docs.anthropic.com/en/docs/about-claude/models",
            file=sys.stderr,
        )


def find_tool_use(blocks) -> ToolUseBlock | None:
    """Claude may return text and tool_use blocks; pick the tool call."""
    for block in blocks:
        if isinstance(block, ToolUseBlock):
            return block
    return None


async def run_agent_loop(
    client: Anthropic,
    session: ClientSession,
    *,
    model: str,
    user_message: str,
    max_tokens: int = 1024,
) -> None:
    list_tools_result = await session.list_tools()
    anthropic_tools = mcp_tools_for_claude(list_tools_result)

    print(f"MCP tools available: {[t['name'] for t in anthropic_tools]}\n")

    messages: list[dict] = [{"role": "user", "content": user_message}]

    while True:
        try:
            response = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                messages=messages,
                tools=anthropic_tools,
            )
        except APIError as exc:
            explain_api_error(exc)
            return

        # Show any text Claude printed before using a tool
        for block in response.content:
            if hasattr(block, "text") and block.text:
                print(f"Claude: {block.text}")

        if response.stop_reason != "tool_use":
            print(f"\nDone (stop_reason={response.stop_reason})")
            break

        tool_use = find_tool_use(response.content)
        if tool_use is None:
            print("stop_reason was tool_use but no ToolUseBlock found.", file=sys.stderr)
            break

        print(f"\n→ Calling MCP tool: {tool_use.name}({tool_use.input})")

        result = await session.call_tool(tool_use.name, tool_use.input)
        result_text = tool_result_text(result)
        print(f"← Tool returned: {result_text}\n")

        # Claude must see: (1) its own tool_use request, (2) your tool_result with matching id
        messages.append({"role": "assistant", "content": response.content})
        messages.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_use.id,
                        "content": result_text,
                    }
                ],
            }
        )


async def main() -> None:
    api_key = require_api_key()
    model = os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    user_message = os.environ.get(
        "USER_MESSAGE", "Say hello to Rajeev, then add 17 and 25 using your tools."
    )

    client = Anthropic(api_key=api_key)

    server_script = PROJECT_DIR / "server.py"
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server_script)],
        cwd=str(PROJECT_DIR),
    )

    print(f"Starting MCP server: {server_script}\n")

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            await run_agent_loop(
                client,
                session,
                model=model,
                user_message=user_message,
            )


if __name__ == "__main__":
    asyncio.run(main())
