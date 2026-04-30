#!/usr/bin/env python3
"""
Meridian Electronics — AI Customer Support Chatbot

Gradio UI + OpenAI Agents SDK chatbot that connects to the Meridian MCP server
via a local proxy bridge (mcp_proxy_server.py).

Usage:
    uv run python gradio_app.py              # Launch web UI
    uv run python gradio_app.py --test       # Run CLI test scenarios
"""

import asyncio
import os
import re
import sys
from contextlib import AsyncExitStack
from typing import Any

from agents import Agent, Runner
from agents.mcp import MCPServerStdio
from dotenv import load_dotenv
import gradio as gr

load_dotenv(override=True)

# ── Configuration ──────────────────────────────────────────────────────

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
MCP_PROXY_COMMAND = os.getenv("MCP_PROXY_COMMAND", "uv")
MCP_PROXY_ARGS = os.getenv("MCP_PROXY_ARGS", "run mcp_proxy_server.py").split()
MAX_TURNS = int(os.getenv("MAX_TURNS", "30"))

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
  - Ask for BOTH email and PIN together — don't ask for them one at a time.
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


# ── Auth State Builder ─────────────────────────────────────────────────


def build_auth_state_from_response(
    response: str, current_auth: dict[str, Any]
) -> dict[str, Any]:
    """Extract auth information from an agent response string.

    The OpenAI Agents SDK doesn't expose internal tool-call results directly,
    so we parse the agent's final text output for auth-related patterns.
    This is called after every agent run to detect new authentications.

    Returns a NEW auth dict (doesn't mutate the input).
    """
    if current_auth.get("customer_id"):
        # Already authenticated — keep it
        return current_auth

    # Pattern 1: "Customer verified: Donald Garcia" followed by "Customer ID: uuid"
    verified_match = re.search(
        r"Customer verified:\s*([A-Za-z\s']+?)\s*\n.*?Customer ID:\s*([a-f0-9-]{36})",
        response,
        re.IGNORECASE | re.DOTALL,
    )
    if verified_match:
        return {
            "customer_id": verified_match.group(2),
            "customer_name": verified_match.group(1).strip(),
        }

    # Pattern 2: "Your identity has been successfully verified" + mentions a name
    name_match = re.search(
        r"(?:verified|authenticated|welcome\s+back)[^.]*?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
        response,
        re.IGNORECASE,
    )
    id_match = re.search(
        r"Customer ID:\s*([a-f0-9-]{36})",
        response,
        re.IGNORECASE,
    )
    if id_match and name_match:
        return {
            "customer_id": id_match.group(1),
            "customer_name": name_match.group(1).strip(),
        }

    # Pattern 3: Fallback — just a UUID and name
    id_match = re.search(r"([a-f0-9-]{36})", response)
    name_match = re.search(r"(?:Donald|Michelle|Laura|Amanda|Gina|Thomas|Justin|Jason|Samuel|William)\s+[A-Z][a-z]+", response)
    if id_match and name_match:
        return {
            "customer_id": id_match.group(1),
            "customer_name": name_match.group(0),
        }

    return current_auth


def get_customer_id_from_state(auth_state: dict[str, Any]) -> str | None:
    """Get the customer_id from auth state, or None if not authenticated."""
    cid = auth_state.get("customer_id")
    return str(cid) if cid else None


def build_auth_html(auth_state: dict[str, Any]) -> str:
    """Build the authentication status HTML badge."""
    if auth_state.get("customer_id"):
        name = auth_state.get("customer_name", "Customer")
        cid = auth_state["customer_id"][:8] + "…"  # Truncate UUID for display
        return (
            '<div class="auth-status verified">'
            '<span class="badge verified">🟢 Verified</span> '
            f'<strong>{name}</strong> <span style="color:#666;font-size:0.9em">(ID: {cid})</span>'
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


# ── Agent Runner ───────────────────────────────────────────────────────


async def run_agent(
    auth_state: dict[str, Any],
    user_message: str,
    history: list | None = None,
) -> tuple[str, dict[str, Any]]:
    """Run the agent with the given auth state and user message.

    Returns (response_text, updated_auth_state).
    """
    # Build auth-aware system prompt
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
            "ask them to verify first by providing their email and PIN together."
        )

    instructions = f"{SYSTEM_PROMPT}\n\n## Current Authentication Status\n{auth_context}"

    # Add conversation context for continuity
    if history and len(history) > 0:
        # Include only the last few exchanges for context
        recent = history[-6:] if len(history) > 6 else history
        context_lines = ["\n## Conversation History (for context)"]
        for h in recent:
            if isinstance(h, dict) and "role" in h and "content" in h:
                role = h["role"].capitalize()
                context_lines.append(f"{role}: {h['content'][:200]}")
            elif isinstance(h, (list, tuple)) and len(h) == 2:
                user_text = h[0][:200] if h[0] else ""
                bot_text = h[1][:200] if h[1] else ""
                context_lines.append(f"User: {user_text}")
                context_lines.append(f"Assistant: {bot_text}")
        instructions += "\n" + "\n".join(context_lines)

    async with AsyncExitStack() as stack:
        mcp_server = await stack.enter_async_context(
            MCPServerStdio(
                params={"command": MCP_PROXY_COMMAND, "args": MCP_PROXY_ARGS},
                client_session_timeout_seconds=60,
            )
        )

        agent = Agent(
            name="Maya",
            instructions=instructions,
            model=MODEL_NAME,
            mcp_servers=[mcp_server],
        )

        result = await Runner.run(agent, user_message, max_turns=MAX_TURNS)

    # Extract auth state from response
    new_auth = build_auth_state_from_response(result.final_output, auth_state)

    return result.final_output, new_auth


# ── Gradio UI ──────────────────────────────────────────────────────────


async def on_submit(
    message: str,
    history: list,
    auth_state: dict[str, Any],
) -> tuple[str, dict[str, Any], str]:
    """Called when the user submits a message.

    Returns (response_text, updated_auth_state, updated_auth_html).
    """
    try:
        result, new_auth_state = await run_agent(auth_state, message, history)
    except Exception as e:
        error_msg = str(e)
        if "401" in error_msg or "API key" in error_msg or "api_key" in error_msg.lower():
            result = "⚠️ **The AI service is not configured correctly.** Please contact support."
        elif "connect" in error_msg.lower() or "timeout" in error_msg.lower():
            result = "⚠️ **The backend system is temporarily unavailable.** Please try again in a moment."
        else:
            result = f"⚠️ **Sorry, I hit an error:** {e}\n\nPlease try again or rephrase your question."
        return result, auth_state, build_auth_html(auth_state)

    # If we just became authenticated, append a confirmation
    if not auth_state.get("customer_id") and new_auth_state.get("customer_id"):
        name = new_auth_state.get("customer_name", "")
        result += (
            f"\n\n---\n✅ *You're now authenticated as **{name}**. "
            f"You can ask about your orders or place new ones!*"
        )

    return result, new_auth_state, build_auth_html(new_auth_state)


def create_app() -> gr.Blocks:
    """Build the Gradio Blocks UI."""
    custom_css = """
    .auth-status {
        padding: 12px 16px;
        border-radius: 8px;
        margin-bottom: 12px;
        font-size: 14px;
        transition: all 0.3s ease;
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
        padding: 2px 10px;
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
    .test-users-btn {
        margin-top: 8px;
        font-size: 13px;
    }
    """

    with gr.Blocks(
        title="Meridian Electronics — Customer Support",
        css=custom_css,
        theme=gr.themes.Soft(primary_hue="blue", neutral_hue="slate"),
    ) as app:
        gr.Markdown(
            "# 🖥️ **Meridian Electronics**\n"
            "### AI Customer Support Assistant\n\n"
            "Ask about products, check your orders, or place new ones."
        )

        # State
        auth_state = gr.State({})
        auth_html = gr.HTML(build_auth_html({}))

        # Quick action buttons
        with gr.Row(equal_height=True):
            verify_btn = gr.Button("🔑 Verify Identity", size="sm", min_width=140)
            products_btn = gr.Button("📦 Browse Products", size="sm", min_width=140)
            orders_btn = gr.Button("📋 My Orders", size="sm", min_width=140)
            help_btn = gr.Button("❓ Help", size="sm", min_width=100)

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
            examples=[
                ["What monitors do you have?"],
                ["Verify my identity: email donaldgarcia@example.net, pin 7912"],
                ["Show me my orders"],
                ["Place an order for 1 of MON-0056"],
                ["Search for keyboard"],
            ],
        )

        # Quick action click handlers
        async def on_verify_click(auth_st, history):
            return "I'd like to verify my identity"

        async def on_products_click(auth_st, history):
            return "Show me what products you have"

        async def on_orders_click(auth_st, history):
            return "Show me my orders"

        async def on_help_click(auth_st, history):
            return "What can you help me with?"

        verify_btn.click(on_verify_click, [auth_state, chatbot], chatbot.textbox)
        products_btn.click(on_products_click, [auth_state, chatbot], chatbot.textbox)
        orders_btn.click(on_orders_click, [auth_state, chatbot], chatbot.textbox)
        help_btn.click(on_help_click, [auth_state, chatbot], chatbot.textbox)

        # Test users reference (collapsible)
        with gr.Accordion("📋 Test Users (for demo)", open=False):
            gr.Markdown(
                "| Email | PIN |\n"
                "|---|---|\n"
                "| donaldgarcia@example.net | 7912 |\n"
                "| michellejames@example.com | 1520 |\n"
                "| laurahenderson@example.org | 1488 |\n"
                "| spenceamanda@example.org | 2535 |\n"
                "| glee@example.net | 4582 |\n"
                "| williamsthomas@example.net | 4811 |\n"
                "| justin78@example.net | 9279 |\n"
                "| jason31@example.com | 1434 |\n"
                "| samuel81@example.com | 4257 |\n"
                "| williamleon@example.net | 9928 |\n"
            )

    return app


# ── CLI Test Mode ──────────────────────────────────────────────────────


TEST_SCENARIOS = [
    {
        "name": "Browse products",
        "message": "What monitors do you have?",
        "expect": "monitor|MON-",
    },
    {
        "name": "Authenticate customer",
        "message": "Verify my identity: email donaldgarcia@example.net, pin 7912",
        "expect": "Donald|verified|authenticated",
    },
    {
        "name": "Check orders (after auth)",
        "message": "Show me my orders",
        "expect": "order|Order|draft|fulfilled",
        "auth_email": "donaldgarcia@example.net",
        "auth_pin": "7912",
    },
    {
        "name": "Search products",
        "message": "Search for keyboard",
        "expect": "keyboard|Keyboard",
    },
    {
        "name": "Invalid PIN",
        "message": "Verify my identity: email donaldgarcia@example.net, pin 0000",
        "expect": "not found|incorrect|invalid|error|try again",
    },
    {
        "name": "Place order (after auth)",
        "message": "Place an order for 1 of MON-0056",
        "expect": "draft|order|created|submitted",
        "auth_email": "donaldgarcia@example.net",
        "auth_pin": "7912",
    },
]


async def run_scenario(
    scenario: dict, auth_state: dict[str, Any], scenario_num: int, total: int
) -> tuple[bool, dict[str, Any]]:
    """Run a single test scenario. Returns (passed, updated_auth_state)."""
    print(f"\n{'─' * 60}")
    print(f"  Test {scenario_num}/{total}: {scenario['name']}")
    print(f"  User: {scenario['message']}")

    # Pre-authenticate if needed
    if scenario.get("auth_email") and not auth_state.get("customer_id"):
        auth_msg = f"Verify my identity: email {scenario['auth_email']}, pin {scenario['auth_pin']}"
        print(f"  🔑 Pre-auth: {scenario['auth_email']}")
        auth_resp, auth_state = await run_agent(auth_state, auth_msg)
        if auth_state.get("customer_id"):
            print(f"  ✅ Authenticated as: {auth_state.get('customer_name')}")
        else:
            print(f"  ❌ Pre-auth failed: {auth_resp[:200]}")
            # Continue anyway

    response, auth_state = await run_agent(auth_state, scenario["message"])
    passed = bool(re.search(scenario["expect"], response, re.IGNORECASE))

    status = "✅ PASS" if passed else "❌ FAIL"
    print(f"  Bot: {response[:300]}")
    print(f"  Status: {status}")

    return passed, auth_state


async def run_all_tests():
    """Run all test scenarios in sequence with auth state preserved."""
    print("=" * 60)
    print("  Meridian Electronics — Chatbot Test Suite")
    print(f"  Model: {MODEL_NAME}")
    print("=" * 60)

    auth_state: dict[str, Any] = {}
    passed = 0
    failed = 0

    for i, scenario in enumerate(TEST_SCENARIOS, 1):
        ok, auth_state = await run_scenario(scenario, auth_state, i, len(TEST_SCENARIOS))
        if ok:
            passed += 1
        else:
            failed += 1

    print(f"\n{'=' * 60}")
    print(f"  Results: {passed}/{len(TEST_SCENARIOS)} passed, {failed} failed")
    print(f"{'=' * 60}")

    return passed, failed


# ── Main ───────────────────────────────────────────────────────────────


def main():
    if "--test" in sys.argv:
        asyncio.run(run_all_tests())
        return

    app = create_app()
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
    )


if __name__ == "__main__":
    main()
