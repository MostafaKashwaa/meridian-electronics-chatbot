"""
Quick test script — tests the remote MCP server directly via Streamable HTTP.
Also tests the local proxy server.

Usage:
    uv run python test_mcp.py
"""

import asyncio
import json
import sys

REMOTE_URL = "https://order-mcp-74afyau24q-uc.a.run.app/mcp"


async def test_remote_direct():
    """Test the remote MCP server directly via Streamable HTTP."""
    print("=" * 60)
    print("🧪 Test 1: Remote MCP Server (direct Streamable HTTP)")
    print("=" * 60)

    from contextlib import AsyncExitStack
    from mcp.client.streamable_http import streamable_http_client
    from mcp.client.session import ClientSession

    stack = AsyncExitStack()
    try:
        transport_ctx = await stack.enter_async_context(
            streamable_http_client(REMOTE_URL)
        )
        read_stream, write_stream, get_session_id = transport_ctx
        session = await stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        await session.initialize()

        # List tools
        tools_result = await session.list_tools()
        print(f"\n✅ Connected! Found {len(tools_result.tools)} tools:")
        for tool in tools_result.tools:
            print(f"   - {tool.name}: {tool.description[:70]}")

        # Test: list_products
        print("\n--- Test: list_products (no filter) ---")
        result = await session.call_tool("list_products", {})
        text = result.content[0].text if result.content else "No result"
        print(f"Result: {text[:500]}")

        # Test: search_products
        print("\n--- Test: search_products('monitor') ---")
        result = await session.call_tool("search_products", {"query": "monitor"})
        text = result.content[0].text if result.content else "No result"
        print(f"Result: {text[:500]}")

        # Test: verify_customer_pin with known test user
        print("\n--- Test: verify_customer_pin ---")
        result = await session.call_tool(
            "verify_customer_pin",
            {"email": "donalgarcia@example.net", "pin": "7912"},
        )
        text = result.content[0].text if result.content else "No result"
        print(f"Result: {text[:500]}")

        print("\n✅ All remote tests passed!")
        return True
    except Exception as e:
        print(f"\n❌ Remote test failed: {e}")
        return False
    finally:
        await stack.aclose()


async def test_proxy_server():
    """Test the local proxy server via MCPServerStdio."""
    print("\n" + "=" * 60)
    print("🧪 Test 2: Local Proxy Server (via MCPServerStdio)")
    print("=" * 60)

    from agents.mcp import MCPServerStdio

    try:
        async with MCPServerStdio(
            params={"command": "uv", "args": ["run", "mcp_proxy_server.py"]},
            client_session_timeout_seconds=30,
        ) as server:
            tools = await server.list_tools()
            print(f"\n✅ Proxy connected! Found {len(tools)} tools:")
            for tool in tools:
                print(f"   - {tool.name}: {tool.description[:70]}")

            print("\n✅ Proxy server test passed!")
            return True
    except Exception as e:
        print(f"\n❌ Proxy server test failed: {e}")
        return False


async def test_agent_with_proxy():
    """Test the agent with the proxy server (requires OPENAI_API_KEY)."""
    import os

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key or api_key.startswith("sk-your") or api_key == "":
        print("\n⚠️ Skipping agent test — no valid OPENAI_API_KEY set.")
        print("   Set it in .env or export OPENAI_API_KEY=sk-...")
        return False

    print("\n" + "=" * 60)
    print("🧪 Test 3: Agent with Proxy (requires API key)")
    print("=" * 60)

    from agents import Agent, Runner, trace
    from agents.mcp import MCPServerStdio

    try:
        async with MCPServerStdio(
            params={"command": "uv", "args": ["run", "mcp_proxy_server.py"]},
            client_session_timeout_seconds=30,
        ) as server:
            agent = Agent(
                name="test_agent",
                instructions="You are a helpful assistant with access to product tools.",
                model="gpt-4o-mini",
                mcp_servers=[server],
            )
            with trace(workflow_name="Test Agent"):
                result = await Runner.run(
                    agent,
                    "List 2 products for me.",
                    max_turns=10,
                )
            print(f"\n✅ Agent responded!")
            print(f"Response: {result.final_output[:300]}")
            return True
    except Exception as e:
        print(f"\n❌ Agent test failed: {e}")
        return False


async def main():
    """Run all tests."""
    print("🔬 MCP Connection Tests\n")

    # Check env vars
    from dotenv import load_dotenv
    load_dotenv(override=True)

    import os
    api_key = os.getenv("OPENAI_API_KEY", "")
    if api_key and not api_key.startswith("sk-your"):
        print(f"✅ OPENAI_API_KEY is set")
    else:
        print("⚠️ OPENAI_API_KEY not set — agent test will be skipped")

    remote_ok = await test_remote_direct()
    if not remote_ok:
        print("\n❌ Remote server is unreachable. Check URL or network.")
        print("   Continuing with proxy tests...")

    proxy_ok = await test_proxy_server()
    if not proxy_ok and remote_ok:
        print("\n❌ Proxy server failed. Check mcp_proxy_server.py.")
        return

    await test_agent_with_proxy()

    print("\n" + "=" * 60)
    print("📋 Summary")
    print("=" * 60)
    print(f"Remote server: {'✅ OK' if remote_ok else '❌ FAILED'}")
    print(f"Proxy server:  {'✅ OK' if proxy_ok else '❌ FAILED'}")
    if api_key and not api_key.startswith("sk-your"):
        print(f"Agent test:    Check output above")


if __name__ == "__main__":
    asyncio.run(main())
