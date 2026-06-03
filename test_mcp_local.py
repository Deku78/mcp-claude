"""
Test MCP server tools without calling Claude (no API credits needed).

    python test_mcp_local.py
"""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

PROJECT_DIR = Path(__file__).resolve().parent


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(PROJECT_DIR / "server.py")],
        cwd=str(PROJECT_DIR),
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Tools:", [t.name for t in tools.tools])

            hello = await session.call_tool("say_hello", {"name": "Rajeev"})
            print("say_hello:", hello.content[0].text)

            total = await session.call_tool("add", {"a": 17, "b": 25})
            print("add:", total.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
