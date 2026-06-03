# MCP + Claude learning project

A minimal **Model Context Protocol (MCP)** setup: a Python server exposes tools, and a Python client connects Claude to those tools so the model can call them during a chat.

---

## Big picture: what is MCP?

**MCP** is a standard way for an AI app to talk to **external capabilities** (tools, files, databases, APIs) through a small **server** process.

Think of it like USB for AI tools:

| Piece | Role | In this project |
|-------|------|-----------------|
| **MCP server** | Offers tools (and optionally resources/prompts) | `server.py` |
| **MCP client** | Connects to the server, lists tools, runs them | `client.py` (via `ClientSession`) |
| **Host app** | Decides *when* to call tools (often an LLM) | Claude via Anthropic API |

Cursor, Claude Desktop, and other apps can attach MCP servers the same way—your project is the same idea, but you wrote the host app yourself in Python.

---

## How the pieces connect

```mermaid
sequenceDiagram
    participant You
    participant Client as client.py
    participant Claude as Anthropic API
    participant MCP as server.py

    You->>Client: python client.py
    Client->>MCP: start process (stdio)
    Client->>MCP: initialize / list_tools
    Client->>Claude: messages + tool definitions
    Claude-->>Client: tool_use (e.g. say_hello)
    Client->>MCP: call_tool(name, input)
    MCP-->>Client: result text
    Client->>Claude: tool_result
    Claude-->>Client: final answer
```

**Transport:** `stdio` means the client launches `python server.py` as a subprocess and talks over stdin/stdout. No HTTP port required—great for local tools.

---

## File guide

### `server.py` — MCP server

- Uses **FastMCP** (`from mcp.server.fastmcp import FastMCP`).
- Functions decorated with `@mcp.tool()` become tools Claude can discover.
- Docstrings (e.g. on `add`) become tool **descriptions** the model reads when choosing what to call.
- `mcp.run()` starts the stdio server and waits for requests.

### `client.py` — host + agent loop

1. Loads secrets from `.env` (never hardcode API keys).
2. Spawns the server with `stdio_client` + `StdioServerParameters`.
3. `session.initialize()` then `session.list_tools()`.
4. Converts MCP tools → Claude’s `tools` format (`mcp_tools_for_claude`).
5. Sends a user message to Claude.
6. **Agent loop** (the heart of tool use):
   - If Claude returns `stop_reason == "tool_use"`, run the tool on the MCP server.
   - Append Claude’s `tool_use` block and a `tool_result` message (with matching `tool_use_id`).
   - Call Claude again until it stops without requesting tools.

### `client_sdk.py` — same flow, official Claude SDK helpers

Uses the open-source [Claude SDK for Python](https://github.com/anthropics/anthropic-sdk-python) (MIT):

- `async_mcp_tool()` — converts each MCP tool and runs it when Claude asks
- `tool_runner()` — runs the full agent loop for you

```bash
pip install "anthropic[mcp]"
python client_sdk.py
```

**Learning tip:** do `client.py` first (see the loop), then `client_sdk.py` (see what the SDK hides).

### `test_mcp_local.py` — MCP only, no API bill

Tests `server.py` tools without calling Claude (no credits needed).

### Why the old client broke (common mistakes)

| Problem | Fix in this repo |
|---------|------------------|
| API key in source | `ANTHROPIC_API_KEY` in `.env` |
| Passing raw `list_tools()` to Claude | Convert to `{ name, description, input_schema }` |
| Feeding tool output as plain string | Use `type: "tool_result"` + `tool_use_id` |
| Assuming `content[0]` is always the tool | Scan for `ToolUseBlock` |
| Wrong working directory for `server.py` | `cwd=PROJECT_DIR`, full path to script |

---

## Publish to GitHub

1. **Never commit `.env`** — it is in `.gitignore`. Only `.env.example` (placeholders) goes in the repo.
2. If a key was ever in code or `.env.example`, **revoke it** in the [Anthropic console](https://console.anthropic.com/) and create a new one.
3. Install [Git for Windows](https://git-scm.com/download/win), then from the `mcp-project` folder:

```powershell
cd "C:\Users\poler\Desktop\My Mini Projects\mcp-project"
git init
git add .
git status
git commit -m "Initial commit: MCP server and Claude clients"
```

4. On GitHub: **New repository** → name it (e.g. `mcp-claude-learning`) → do **not** add a README if you already have one locally.
5. Push (replace `YOUR_USER` and `REPO_NAME`):

```powershell
git branch -M main
git remote add origin https://github.com/YOUR_USER/REPO_NAME.git
git push -u origin main
```

Use [GitHub Desktop](https://desktop.github.com/) instead if you prefer a GUI.

---

## Setup and run

### 1. Revoke the old exposed key

If an API key ever lived in `client.py` or git history, **revoke it** in the [Anthropic console](https://console.anthropic.com/) and create a new one.

### 2. Install dependencies

```bash
cd mcp-project
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure environment

```bash
copy .env.example .env
```

Edit `.env` and set `ANTHROPIC_API_KEY`. Optional: change `USER_MESSAGE` or `ANTHROPIC_MODEL`.

### 4. Run

```bash
python client.py
```

You should see listed tools, Claude calling `say_hello` and/or `add`, and a final answer.

Test the server alone (it will wait for a client—normal for stdio):

```bash
python server.py
```

---

## Concepts to internalize

### Tool schema

Claude only sees what you send in `tools`: name, description, and JSON Schema (`input_schema`). MCP builds that schema from your Python types (`name: str`, `a: int`, etc.).

### Agent loop

One user question can trigger **multiple** round trips:

1. User message → Claude  
2. Claude → `tool_use` → you execute → `tool_result` → Claude  
3. Repeat until `stop_reason` is not `tool_use` (often `end_turn`).

Your code owns the loop; Claude does not call MCP directly.

### Stop reasons

- `tool_use` — model wants you to run a tool and send results back.  
- `end_turn` — model finished (maybe after tools).  
- Others (`max_tokens`, etc.) — handle or increase `max_tokens`.

---

## How to make this project even better

Ordered from “do next” to “when you’re comfortable”:

1. **Interactive chat** — Read input in a loop instead of one `USER_MESSAGE`; keep the same tool loop inside.
2. **More useful tools** — Read a file, fetch a URL, query SQLite; each new `@mcp.tool()` teaches schema + safety.
3. **Resources & prompts** — MCP also supports `list_resources` / `read_resource` and server-side prompt templates.
4. **Use Anthropic’s MCP helpers** — `pip install "anthropic[mcp]"` and `async_mcp_tool` + `tool_runner` can replace manual conversion (less code, less learning visibility).
5. **Remote MCP** — Claude API can attach URL-based MCP servers (`mcp_servers` beta) so you don’t spawn a local subprocess.
6. **Register in Cursor** — Add this server to Cursor MCP settings so the IDE agent uses your tools while you code.
7. **Logging** — Log each tool name + args (redact secrets) to debug what Claude requested.
8. **Tests** — Call `say_hello` / `add` directly in unit tests without Claude (test the server logic only).
9. **Packaging** — `pyproject.toml`, pin versions, document Python 3.10+.
10. **Security** — Validate paths for file tools; never let tools run shell commands from raw model input without allowlists.

---

## Glossary

| Term | Meaning |
|------|---------|
| **MCP** | Model Context Protocol — standard for tools/resources between AI and services |
| **FastMCP** | High-level Python helper to define MCP servers quickly |
| **stdio transport** | Client and server talk over subprocess pipes |
| **tool_use** | Claude’s message block asking you to run a tool |
| **tool_result** | Your message block returning output for that `tool_use_id` |

---

## Further reading

- [Model Context Protocol](https://modelcontextprotocol.io/)
- [Anthropic tool use](https://docs.anthropic.com/en/docs/build-with-claude/tool-use)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
