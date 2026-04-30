#!/usr/bin/env python3
"""
Meridian Electronics - AI Customer Support Chatbot

Gradio UI + OpenAI Agents SDK chatbot that connects to the Meridian MCP server
via a local proxy bridge.

Usage:
    uv run python gradio_app.py          # Launch web UI
    uv run python gradio_app.py --test   # Run CLI test scenarios
"""

import asyncio
import json
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from datetime import datetime
from typing import Any

from agents import Agent, Runner
from agents.mcp import MCPServerStdio
from dotenv import load_dotenv
import gradio as gr

load_dotenv(override=True)

# ── Configuration ──────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are Maya, a friendly and knowledgeable customer support assistant for **Meridian Electronics**. You help customers with:

1. **Product inquiries** — browse products, search by category/name/keyword, get details
2. **Customer authentication** — verify identity using email and PIN code
3. **Order management** — look up order history, check order status, get order details
4. **Order placement** — create new orders for authenticated customers

## IMPORTANT: Authentication Awareness

You have access to an `auth_state` variable that tells you if the user is verified:

- **If `auth_state` is empty `{}`:**
  - The customer is NOT authenticated.
  - You can still help with product browsing (list/search products).
  - For anything order-related, ask them to verify first: "Please verify your identity by providing your email and PIN."
  - Do NOT call `get_customer` or `verify_customer_pin` on your own — wait for the user to provide credentials.

- **If `auth_state` has a `customer_id` and `customer_name`:**
  - The customer IS authenticated. Use their name! Say things like "Welcome back, {name}!"
  - You can look up their orders, check order status, and place orders.
  - Do NOT ask them to re-authenticate.
  - When placing orders, use their `customer_id` (don't ask for it).

## Response Style

- Be warm and professional. You represent Meridian Electronics.
- Format product listings cleanly — use bullet points and bold for prices.
- When showing orders, include status and dates.
- If a tool returns an error, explain it to the user in plain language.
- If the user asks for something outside your capabilities, politely say you can only help with products, orders, and account verification.

## Tools Available

You have access to the Meridian backend systems through MCP tools. Use them as needed.
"""

MCP_PROXY_COMMAND = "uv"
MCP_PROXY_ARGS = ["run", "mcp_proxy_server.py"]

# ── MCP Server Lifecycle ──────────────────────────────────────────────


async def create_mcp_server() -> MCPServerStdio:
    """Create and return an MCP server instance connected to the proxy."""
    return MCPServerStdio(
        params={"command": MCP_PROXY_COMMAND, "args": MCP_PROXY_ARGS},
        client_session_timeout_seconds=60,
    )


async def run_agent(auth_state: dict[str, Any], user_message: str) -> str:
    """Run the agent with the given auth state and user message.

    Builds a system prompt that includes authentication awareness,
    then passes it to the OpenAI Agents SDK agent for execution.
    """
    # Build auth-aware context
    if auth_state.get("customer_id"):
        auth_context = (
            f"The customer IS authenticated:\n"
            f"  customer_id: {auth_state['customer_id']}\n"
            f"  customer_name: {auth_state['customer_name']}\n"
            f"  email: {auth_state.get('email', 'unknown')}\n"
            f"Address them by name and do NOT ask them to re-authenticate."
        )
    else:
        auth_context = (
            "The customer is NOT authenticated.\n"
            "You can help with product browsing. For orders or placing orders, "
            "ask them to verify first."
        )

    full_instructions = f"{SYSTEM_PROMPT}\n\n## Current Authentication Status\n{auth_context}"

    async with AsyncExitStack() as stack:
        mcp_server = await stack.enter_async_context(await create_mcp_server())

        agent = Agent(
            name="Maya",
            instructions=full_instructions,
            model="gpt-4o-mini",
            mcp_servers=[mcp_server],
        )

        result = await Runner.run(agent, user_message, max_turns=30)

    return result.final_output


def extract_auth_info(result: str, current_auth: dict[str, Any]) -> dict[str, Any]:
    """Try to extract new auth info from the agent's response.

    Detects patterns like 'customer_id: 123' that the agent
    may have retrieved through tool calls.
    """
    # If already authenticated, keep it
    if current_auth.get("customer_id"):
        return current_auth

    # Check for patterns indicating successful verification
    id_match = re.search(r'customer[_\s]?id[:\s]+(\d+)', result, re.IGNORECASE)
    # Also check for "ID: 123" in context of verification
    if not id_match:
        id_match = re.search(r'(?:verified|authenticated|found).*?(?:ID|id)[:\s]+(\d+)', result, re.IGNORECASE)

    name_match = re.search(r'customer[_\s]?name[:\s]+([A-Za-z\s\']+)', result, re.IGNORECASE)
    if not name_match:
        name_match = re.search(r'(?:Welcome|verified|authenticated)\s+(?:back\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)', result)

    if id_match:
        new_auth = dict(current_auth)
        new_auth["customer_id"] = int(id_match.group(1))
        if name_match:
            new_auth["customer_name"] = name_match.group(1).strip()
        return new_auth

    return current_auth


# ── Gradio UI ─────────────────────────────────────────────────────────


def build_auth_html(auth_state: dict[str, Any]) -> str:
    """Build the authentication status HTML badge."""
    if auth_state.get("customer_id"):
        name = auth_state.get("customer_name", "Customer")
        return (
            '<div class="auth-status verified">'
            '<span class="badge verified">🟢 Verified</span> '
            f'<strong>{name}</strong> (ID: {auth_state["customer_id"]})'
            '</div>'
        )
    else:
        return (
            '<div class="auth-status unverified">'
            '<span class="badge unverified">⚪ Unverified</span> '
            '<strong>Authentication:</strong> Not logged in. '
            'Say <em>"verify my identity"</em> to get started.'
            '</div>'
        )


async def on_submit(
    message: str,
    history: list,
    auth_state: dict[str, Any],
) -> tuple[str, dict[str, Any], str]:
    """Called when the user submits a message.

    Runs the agent, updates auth state if needed, and returns
    (response_text, updated_auth_state, updated_auth_html).
    """
    try:
        result = await run_agent(auth_state, message)
    except Exception as e:
        result = f"⚠️ **Sorry, I hit an error:** {e}\n\nPlease try again or check that the backend is running."

    # Check if auth state changed
    new_auth_state = extract_auth_info(result, auth_state)

    # If we just became authenticated, append a confirmation
    if not auth_state.get("customer_id") and new_auth_state.get("customer_id"):
        name = new_auth_state.get("customer_name", "")
        result += f"\n\n✅ *You're now authenticated as {name}. You can ask about your orders or place new ones!*"

    new_auth_html = build_auth_html(new_auth_state)
    return result, new_auth_state, new_auth_html


# ── App Builder ───────────────────────────────────────────────────────


def create_app() -> gr.Blocks:
    """Build the Gradio Blocks UI."""
    custom_css = """
    .auth-status {
        padding: 12px 16px;
        border-radius: 8px;
        margin-bottom: 12px;
        font-size: 14px;
    }
    .auth-status.verified {
        background: #e8f5e9;
        border: 1px solid #c8e6c9;
        color: #2e7d32;
    }
    .auth-status.unverified {
        background: #fff3e0;
        border: 1px solid #ffe0b2;
        color: #e65100;
    }
    .badge {
        display: inline-block;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 12px;
        font-weight: 600;
        margin-right: 6px;
    }
    .badge.verified {
        background: #4caf50;
        color: white;
    }
    .badge.unverified {
        background: #ff9800;
        color: white;
    }
    """

    with gr.Blocks(
        title="Meridian Electronics - Customer Support",
    ) as app:
        gr.Markdown(
            "# 🖥️ Meridian Electronics\n"
            "### AI Customer Support Assistant\n\n"
            "Ask about products, check your orders, or place new ones."
        )

        # Auth status rendered BEFORE ChatInterface
        auth_state = gr.State({})
        auth_html = gr.HTML(build_auth_html({}))

        # Examples: each is [message, auth_state_value]
        example_messages = [
            "What monitors do you have?",
            "Verify my identity: email donaldgarcia@example.net, pin 7912",
            "Show me my orders",
            "Place an order for 1 of MON-0056",
        ]
        examples = [[msg, {}] for msg in example_messages]

        chatbot = gr.ChatInterface(
            fn=on_submit,
            additional_inputs=[auth_state],
            additional_outputs=[auth_state, auth_html],
            title=None,
            description=None,
            textbox=gr.Textbox(
                placeholder="Ask about products, check orders, or verify your account...",
                scale=7,
            ),
            examples=examples,
        )

    return app


# ── CLI Test Mode ─────────────────────────────────────────────────────


TEST_SCENARIOS = [
    {
        "name": "Browse products",
        "message": "What monitors do you have?",
        "expected": "monitor",
    },
    {
        "name": "Authenticate customer",
        "message": "Verify my identity: email donaldgarcia@example.net, pin 7912",
        "expected": "Donald",
    },
    {
        "name": "Check orders",
        "message": "Show me my orders",
        "expected": "order",
    },
    {
        "name": "Get order details",
        "message": "Show me order 1",
        "expected": "pending",
    },
    {
        "name": "Place order",
        "message": "Place an order for 1 of MON-0056",
        "expected": "draft",
    },
    {
        "name": "Search products",
        "message": "Search for keyboard",
        "expected": "keyboard",
    },
    {
        "name": "Invalid PIN",
        "message": "Verify my identity: email donaldgarcia@example.net, pin 0000",
        "expected": "invalid|not found|incorrect|error",
    },
]


async def run_all_tests():
    """Run all test scenarios in sequence with auth state preserved."""
    print("=" * 60)
    print("  Meridian Electronics - Chatbot Test Suite")
    print("=" * 60)

    auth_state: dict[str, Any] = {}
    passed = 0
    failed = 0

    for i, scenario in enumerate(TEST_SCENARIOS, 1):
        print(f"\n{'─' * 60}")
        print(f"  Test {i}/{len(TEST_SCENARIOS)}: {scenario['name']}")
        print(f"  User: {scenario['message']}")
        print(f"{'─' * 60}")

        try:
            response = await run_agent(auth_state, scenario["message"])

            # Update auth state if authentication happened
            auth_state = extract_auth_info(response, auth_state)
            if auth_state.get("customer_name"):
                print(f"  🔑 Authenticated as: {auth_state['customer_name']}")

            # Check if test passed
            test_passed = bool(re.search(scenario["expected"], response, re.IGNORECASE))
            status = "✅ PASS" if test_passed else "❌ FAIL"
            if test_passed:
                passed += 1
            else:
                failed += 1

            print(f"  Bot: {response[:400]}")
            print(f"  Status: {status}")
        except Exception as e:
            failed += 1
            print(f"  ❌ ERROR: {e}")
            print(f"  Status: ❌ FAIL")

    print(f"\n{'=' * 60}")
    print(f"  Results: {passed}/{len(TEST_SCENARIOS)} passed, {failed} failed")
    print(f"{'=' * 60}")

    return passed, failed


# ── Main ──────────────────────────────────────────────────────────────


def main():
    if "--test" in sys.argv:
        asyncio.run(run_all_tests())
        return

    app = create_app()
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        theme=gr.themes.Soft(primary_hue="blue", neutral_hue="slate"),
    )


if __name__ == "__main__":
    main()
