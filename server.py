"""
MCP server: exposes tools that other programs (or Claude via client.py) can call.

Run standalone (stdio transport — waits for a client):
    python server.py
"""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("my-first-server")


@mcp.tool()
def say_hello(name: str) -> str:
    """Greet someone by name."""
    return f"Hello {name}, your MCP server is working!"


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two integers and return the sum."""
    return a + b


if __name__ == "__main__":
    mcp.run()
