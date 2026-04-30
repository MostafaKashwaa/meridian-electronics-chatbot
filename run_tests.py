#!/usr/bin/env python3
"""
Efficient test runner for the Meridian Chatbot.

Tests the MCP server connectivity and key workflows.
Reports pass/fail for each scenario.

Usage:
    uv run python run_tests.py
"""

import asyncio
import json
import re
import sys
from contextlib import AsyncExitStack

from dotenv import load_dotenv
from mcp.client.streamable_http import streamable_http_client
from mcp.client.session import ClientSession

load_dotenv(override=True)

REMOTE_URL = "https://order-mcp-74afyau24q-uc.a.run.app/mcp"
PASS = 0
FAIL = 0


def check(name: str, condition: bool, detail: str = ""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        print(f"  ❌ {name} — {detail}")


async def call_tool(session, name: str, args: dict | None = None) -> str:
    """Call a tool and return its text content."""
    result = await session.call_tool(name, args or {})
    if result.isError:
        return f"ERROR: {result.content[0].text if result.content else 'Unknown'}"
    return result.content[0].text if result.content else ""


async def test_mcp_connectivity():
    """Test direct MCP server connectivity."""
    print("\n📡 MCP Server Connectivity")
    print("─" * 40)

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
        tool_names = [t.name for t in tools_result.tools]
        check("Connect to MCP server", True)
        check(f"Found {len(tool_names)} tools", len(tool_names) == 8,
              f"Expected 8, got {len(tool_names)}")

        expected_tools = {
            "list_products", "get_product", "search_products",
            "get_customer", "verify_customer_pin",
            "list_orders", "get_order", "create_order",
        }
        missing = expected_tools - set(tool_names)
        check("All 8 tools present", len(missing) == 0,
              f"Missing: {missing}")

        # Test list_products
        result = await call_tool(session, "list_products", {"category": "Monitors"})
        check("list_products works", "MON-" in result and "Monitor" in result)

        # Test search_products
        result = await call_tool(session, "search_products", {"query": "keyboard"})
        check("search_products works", "keyboard" in result.lower())

        # Test verify_customer_pin — valid
        result = await call_tool(session, "verify_customer_pin",
                                 {"email": "donaldgarcia@example.net", "pin": "7912"})
        check("verify_customer_pin — valid", "Customer verified" in result)

        # Extract UUID
        uuid_match = re.search(r"Customer ID:\s*([a-f0-9-]{36})", result)
        customer_uuid = uuid_match.group(1) if uuid_match else ""
        check("Customer UUID extracted", bool(customer_uuid))

        # Test verify_customer_pin — invalid
        result = await call_tool(session, "verify_customer_pin",
                                 {"email": "donaldgarcia@example.net", "pin": "0000"})
        check("verify_customer_pin — invalid PIN",
              "not found" in result.lower() or "incorrect" in result.lower())

        # Test list_orders with UUID
        if customer_uuid:
            result = await call_tool(session, "list_orders", {"customer_id": customer_uuid})
            check("list_orders works", "order" in result.lower() or "found" in result.lower())

        # Test get_product
        result = await call_tool(session, "get_product", {"sku": "MON-0051"})
        check("get_product works", "MON-0051" in result and "24-inch" in result)

        await stack.aclose()
        return True
    except Exception as e:
        check(f"MCP connectivity test", False, str(e)[:100])
        return False


async def test_agent_tool_use():
    """Test that the agent can actually use the tools via the proxy."""
    print("\n🤖 Agent Tool Usage (via Proxy)")
    print("─" * 40)

    from agents import Agent, Runner
    from agents.mcp import MCPServerStdio

    try:
        async with AsyncExitStack() as stack:
            mcp_server = await stack.enter_async_context(
                MCPServerStdio(
                    params={"command": "uv", "args": ["run", "mcp_proxy_server.py"]},
                    client_session_timeout_seconds=30,
                )
            )
            agent = Agent(
                name="test_agent",
                instructions="You help with Meridian Electronics. List some products when asked.",
                model="gpt-4o-mini",
                mcp_servers=[mcp_server],
            )
            result = await Runner.run(agent, "What monitors do you sell?", max_turns=10)
            text = result.final_output
            check("Agent lists monitors", "monitor" in text.lower() or "MON-" in text,
                  f"Response: {text[:100]}")
            return True
    except Exception as e:
        check("Agent works via proxy", False, str(e)[:100])
        return False


async def main():
    """Run all tests."""
    print("=" * 60)
    print("  Meridian Electronics — MCP & Chatbot Tests")
    print("=" * 60)

    await test_mcp_connectivity()
    await test_agent_tool_use()

    print(f"\n{'=' * 60}")
    print(f"  Results: {PASS}/{PASS + FAIL} passed, {FAIL} failed")
    print(f"{'=' * 60}")

    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    exit(asyncio.run(main()))
