# MCP (Model Context Protocol) Usage Guide

## Overview

This document describes the **preferred methods** for using MCP servers in this project.
When implementing features that involve MCP servers, ALWAYS use the patterns described
below. Do NOT use alternative approaches (e.g. raw `mcp` client sessions as the sole
method, or other MCP SDK wrappers) unless specifically instructed otherwise.

The project uses the **OpenAI Agents SDK** (`agents` package) with
`agents.mcp.MCPServerStdio` as the primary integration layer. There are three distinct
approaches documented in the course labs (1–5), each suited for different scenarios.

---

## Environment Setup

Always load environment variables at the start:

```python
from dotenv import load_dotenv
load_dotenv(override=True)
```

Imports you'll typically need:

```python
from agents import Agent, Runner, trace, Tool, FunctionTool
from agents.mcp import MCPServerStdio
from contextlib import AsyncExitStack
```

---

## Approach 1: Direct MCP Server with Agent (Lab 1, 2, 3)

**When to use:** You want to register an MCP server's tools directly onto an OpenAI
Agents SDK Agent. This is the simplest and most common pattern.

### Steps

1. Define the MCP server parameters as a dict with `command`, `args`, and optionally `env`.
2. Use `MCPServerStdio(params=...)` as an async context manager.
3. Optionally list tools with `await server.list_tools()` to inspect them.
4. Pass the server instance into the Agent via `mcp_servers=[mcp_server]`.

### Example — Third-party MCP server (Fetch):

```python
fetch_params = {"command": "uvx", "args": ["mcp-server-fetch"]}

async with MCPServerStdio(params=fetch_params, client_session_timeout_seconds=60) as server:
    agent = Agent(
        name="my_agent",
        instructions="You browse the internet.",
        model="gpt-4.1-mini",
        mcp_servers=[server],
    )
    result = await Runner.run(agent, "Fetch the latest news.")
```

### Example — Custom local Python MCP server:

```python
params = {"command": "uv", "args": ["run", "accounts_server.py"]}

async with MCPServerStdio(params=params, client_session_timeout_seconds=30) as server:
    agent = Agent(
        name="account_manager",
        instructions="You manage accounts.",
        model="gpt-4.1-mini",
        mcp_servers=[server],
    )
    result = await Runner.run(agent, "What's my balance?")
```

### Example — Node.js MCP server (Playwright browser tools):

```python
playwright_params = {"command": "npx", "args": ["@playwright/mcp@latest"]}

async with MCPServerStdio(params=playwright_params, client_session_timeout_seconds=60) as server:
    agent = Agent(
        name="browser_agent",
        instructions="You control a browser.",
        model="gpt-4.1-mini",
        mcp_servers=[server],
    )
    result = await Runner.run(agent, "Navigate to example.com")
```

### Example — Multiple MCP servers on one agent:

```python
async with MCPServerStdio(params=files_params, client_session_timeout_seconds=60) as mcp_server_files:
    async with MCPServerStdio(params=playwright_params, client_session_timeout_seconds=60) as mcp_server_browser:
        agent = Agent(
            name="investigator",
            instructions="You browse and write files.",
            model="gpt-4.1-mini",
            mcp_servers=[mcp_server_files, mcp_server_browser],
        )
        result = await Runner.run(agent, "Find a recipe and save it.")
```

### Example — MCP server with custom environment variables:

```python
params = {
    "command": "npx",
    "args": ["-y", "@modelcontextprotocol/server-brave-search"],
    "env": {"BRAVE_API_KEY": os.getenv("BRAVE_API_KEY")},
}

async with MCPServerStdio(params=params, client_session_timeout_seconds=30) as server:
    agent = Agent(
        name="search_agent",
        instructions="You search the web.",
        model="gpt-4.1-mini",
        mcp_servers=[server],
    )
    result = await Runner.run(agent, "Research Amazon stock.")
```

### Example — MCP server installed from git:

```python
params = {
    "command": "uvx",
    "args": ["--from", "git+https://github.com/polygon-io/mcp_polygon@v0.1.0", "mcp_polygon"],
    "env": {"POLYGON_API_KEY": polygon_api_key},
}
```

---

## Approach 2: Custom MCP Client with `mcp` package + Convert to OpenAI Tools (Lab 2)

**When to use:** You want to consume MCP tools as plain OpenAI function tools
(without using `mcp_servers` parameter on the Agent), for example when you need
to inspect or transform the tools before passing them to the agent, or you're
building a custom client.

### Steps

1. Use `mcp.client.stdio.stdio_client` + `mcp.ClientSession` directly.
2. Call `await session.list_tools()` to get the tools.
3. Convert each MCP tool into an `agents.FunctionTool` by mapping the name,
   description, and `inputSchema` to `FunctionTool`'s schema.
4. Pass the resulting `FunctionTool` list to the Agent via `tools=`.

### Example:

```python
from mcp.client.stdio import stdio_client
from mcp import StdioServerParameters, ClientSession
from agents import FunctionTool
import json

params = StdioServerParameters(command="uv", args=["run", "accounts_server.py"])

async def list_accounts_tools():
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            return tools_result.tools

async def call_accounts_tool(tool_name, tool_args):
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, tool_args)
            return result

async def get_accounts_tools_openai():
    openai_tools = []
    for tool in await list_accounts_tools():
        schema = {**tool.inputSchema, "additionalProperties": False}
        openai_tool = FunctionTool(
            name=tool.name,
            description=tool.description,
            params_json_schema=schema,
            on_invoke_tool=lambda ctx, args, toolname=tool.name: call_accounts_tool(toolname, json.loads(args))
        )
        openai_tools.append(openai_tool)
    return openai_tools

# Usage
openai_tools = await get_accounts_tools_openai()
agent = Agent(
    name="account_manager",
    instructions="You manage accounts.",
    model="gpt-4.1-mini",
    tools=openai_tools,  # Pass converted tools here
)
result = await Runner.run(agent, "What's my balance?")
```

### Reading MCP Resources:

You can also read MCP resources using the same client pattern:

```python
async def read_accounts_resource(name):
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            result = await session.read_resource(f"accounts://accounts_server/{name}")
            return result.contents[0].text
```

---

## Approach 3: Researcher as a Tool — Agent-as-a-Tool Pattern (Lab 4, 5)

**When to use:** You want one agent (e.g. a Researcher) to be callable as a tool
by another agent (e.g. a Trader). This is used for hierarchical agent architectures
where a sub-agent is turned into a tool via `agent.as_tool()`.

### Steps

1. Create the sub-agent (Researcher) with its own MCP servers.
2. Convert the sub-agent into a `Tool` using `agent.as_tool(...)`.
3. Pass that tool to the parent Agent (Trader) via `tools=[researcher_tool]`.
4. The parent agent also has its own MCP servers via `mcp_servers=[]`.

### Example:

```python
async def get_researcher(mcp_servers) -> Agent:
    instructions = f"""You are a financial researcher. Search the web for news,
look for opportunities, and summarize findings.
The current datetime is {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}"""
    researcher = Agent(
        name="Researcher",
        instructions=instructions,
        model="gpt-4.1-mini",
        mcp_servers=mcp_servers,
    )
    return researcher

async def get_researcher_tool(mcp_servers) -> Tool:
    researcher = await get_researcher(mcp_servers)
    return researcher.as_tool(
        tool_name="Researcher",
        tool_description="This tool researches online for news and opportunities. "
                         "Describe what kind of research you're looking for.",
    )

# Usage in main agent
researcher_mcp_servers = [
    MCPServerStdio({"command": "uvx", "args": ["mcp-server-fetch"]}, client_session_timeout_seconds=30),
    MCPServerStdio({"command": "npx", "args": ["-y", "@modelcontextprotocol/server-brave-search"], "env": brave_env}, client_session_timeout_seconds=30),
]

trader_mcp_servers = [
    MCPServerStdio({"command": "uv", "args": ["run", "accounts_server.py"]}, client_session_timeout_seconds=30),
    MCPServerStdio({"command": "uv", "args": ["run", "market_server.py"]}, client_session_timeout_seconds=30),
]

# Connect to MCP servers first
for server in researcher_mcp_servers + trader_mcp_servers:
    await server.connect()

researcher_tool = await get_researcher_tool(researcher_mcp_servers)

trader = Agent(
    name="Ed",
    instructions="You are a trader managing a portfolio.",
    tools=[researcher_tool],
    mcp_servers=trader_mcp_servers,
    model="gpt-4o-mini",
)
result = await Runner.run(trader, "Make trading decisions.", max_turns=30)
```

---

## Approach 4: Multiple MCP Servers with `AsyncExitStack` (Lab 4, 5)

**When to use:** You have many MCP servers and want to avoid deeply nested
`async with` blocks. Use `AsyncExitStack` to enter all contexts at once.

### Example:

```python
from contextlib import AsyncExitStack

trader_mcp_server_params = [
    {"command": "uv", "args": ["run", "accounts_server.py"]},
    {"command": "uv", "args": ["run", "push_server.py"]},
    {"command": "uvx", "args": ["mcp-server-fetch"]},
]

async with AsyncExitStack() as stack:
    mcp_servers = [
        await stack.enter_async_context(
            MCPServerStdio(params, client_session_timeout_seconds=120)
        )
        for params in trader_mcp_server_params
    ]
    agent = Agent(
        name="trader",
        instructions="You are a trader.",
        model="gpt-4.1-mini",
        mcp_servers=mcp_servers,
    )
    result = await Runner.run(agent, "Trade.")
```

This is equivalent to nested `async with` blocks but much cleaner.

---

## Writing Your Own MCP Server (Lab 2)

Use the `mcp.server.fastmcp.FastMCP` class. This is the **preferred** way to
create custom MCP servers.

### Example:

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("my_server")

@mcp.tool()
async def my_tool(param: str) -> str:
    """Description of the tool.

    Args:
        param: Description of the parameter
    """
    # Your logic here
    return f"Result: {param}"

@mcp.resource("myscheme://resource/{name}")
async def read_resource(name: str) -> str:
    """A resource that provides information."""
    return f"Information about {name}"

if __name__ == "__main__":
    mcp.run(transport='stdio')
```

Run it with:
```python
params = {"command": "uv", "args": ["run", "my_server.py"]}
```

### Usage patterns for custom servers:

| Launch Method | Command | Args |
|---|---|---|
| Python script (local) | `"uv"` | `["run", "my_server.py"]` |
| Python package (uvx) | `"uvx"` | `["mcp-server-fetch"]` |
| Python package from git | `"uvx"` | `["--from", "git+...", "mcp_polygon"]` |
| Node.js (npx) | `"npx"` | `["@playwright/mcp@latest"]` |
| Node.js (npx -y) | `"npx"` | `["-y", "@modelcontextprotocol/server-filesystem", sandbox_path]` |

---

## Decision Guide: Which Approach to Use

| Situation | Approach |
|---|---|
| Using a single MCP server with an Agent | **Approach 1** — `MCPServerStdio` + `mcp_servers=[server]` |
| Using multiple MCP servers with one Agent | **Approach 4** — `AsyncExitStack` + `mcp_servers=[list]` |
| Need to inspect/transform tools before giving to Agent | **Approach 2** — Custom MCP client + `FunctionTool` conversion |
| Need to read MCP resources | **Approach 2** — `session.read_resource()` |
| Hierarchical agent (one agent calls another) | **Approach 3** — `agent.as_tool()` pattern |
| Writing a custom MCP server | **FastMCP** — `mcp.server.fastmcp.FastMCP` |

---

## Important Notes

- **Always use `MCPServerStdio`** when connecting an MCP server to an OpenAI Agents
  SDK Agent via `mcp_servers=[]`. This is the simplest and most maintainable approach.
- **Always set `client_session_timeout_seconds`** (e.g. 30–120 seconds) to avoid hangs.
- **Use `trace()`** context manager around `Runner.run()` to enable OpenAI tracing.
- **Set `max_turns`** on `Runner.run()` to limit agent loops (typically 30).
- When using `FunctionTool` (Approach 2), always set `"additionalProperties": False`
  in the schema.
- The `dotenv` library should be used to load `.env` files with `override=True`.
