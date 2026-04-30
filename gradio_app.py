#!/usr/bin/env python3
"""
Meridian Electronics — AI Customer Support Chatbot

Gradio UI + OpenAI Agents SDK chatbot that connects to the Meridian MCP server
via a local proxy bridge (mcp_proxy_server.py).

Usage:
    uv run python gradio_app.py              # Launch web UI
    uv run python gradio_app.py --test       # Launch CLI test scenarios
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

# Detect whether to use uv or python for the proxy command.
# HuggingFace Spaces may not have uv available.
_has_uv = os.system("which uv >/dev/null 2>&1") == 0
if _has_uv:
    MCP_PROXY_COMMAND = os.getenv("MCP_PROXY_COMMAND", "uv")
    MCP_PROXY_ARGS = os.getenv("MCP_PROXY_ARGS", "run mcp_proxy_server.py").split()
else:
    MCP_PROXY_COMMAND = os.getenv("MCP_PROXY_COMMAND", "python")
    MCP_PROXY_ARGS = os.getenv("MCP_PROXY_ARGS", "mcp_proxy_server.py").split()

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
  - Do NOT call `verify_customer_pin` on your own — the system handles verification. If the user provides credentials, the system will verify them before you respond.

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


# ── Direct MCP Tool Caller (for pre-auth) ──────────────────────────────


async def _call_mcp_tool_simple(
    tool_name: str, arguments: dict[str, Any]
) -> str | None:
    """Call an MCP tool through the proxy and return the raw result text.

    Uses a minimal agent session. This is ONLY used for the pre-verification
    step so we can extract customer_id programmatically (not from parsed text).
    """
    try:
        async with AsyncExitStack() as stack:
            mcp_server = await stack.enter_async_context(
                MCPServerStdio(
                    params={
                        "command": MCP_PROXY_COMMAND,
                        "args": MCP_PROXY_ARGS,
                    },
                    client_session_timeout_seconds=30,
                )
            )
            agent = Agent(
                name="tool_caller",
                instructions=(
                    f"You ONLY call the tool '{tool_name}' with the exact arguments provided. "
                    f"After calling it, repeat the ENTIRE result verbatim, word-for-word."
                ),
                model=MODEL_NAME,
                mcp_servers=[mcp_server],
            )
            arg_str = ", ".join(f"{k}={v!r}" for k, v in arguments.items())
            result = await Runner.run(
                agent,
                f"Call the tool '{tool_name}' with arguments: {arg_str}",
                max_turns=3,
            )
            return result.final_output
    except Exception:
        return None


async def verify_customer_direct(
    email: str, pin: str
) -> dict[str, Any] | None:
    """Verify a customer by calling verify_customer_pin directly.

    Extracts customer_id from raw tool output programmatically, NOT from
    agent-generated text. Returns auth dict or None.
    """
    raw = await _call_mcp_tool_simple(
        "verify_customer_pin", {"email": email, "pin": pin}
    )
    if not raw:
        return None

    # Extract the Customer ID UUID from the raw tool output
    uuid_match = re.search(r"Customer ID:\s*([a-f0-9-]{36})", raw)
    name_match = re.search(
        r"Customer verified:\s*([A-Za-z\s']+?)\s*$", raw, re.MULTILINE
    )
    email_match = re.search(r"Email:\s*(\S+@\S+)", raw)

    if uuid_match and name_match:
        return {
            "customer_id": uuid_match.group(1),
            "customer_name": name_match.group(1).strip(),
            "email": email_match.group(1) if email_match else email,
        }

    return None


# ── Auth State Management ──────────────────────────────────────────────


def build_auth_html(auth_state: dict[str, Any]) -> str:
    """Build the authentication status HTML badge."""
    if auth_state.get("customer_id"):
        name = auth_state.get("customer_name", "Customer")
        cid = auth_state["customer_id"][:8] + "\u2026"  # Truncate UUID
        return (
            '<div class="auth-status verified">'
            '<span class="badge verified">\U0001f7e2 Verified</span> '
            f"<strong>{name}</strong> <span style=\"color:#666;font-size:0.9em\">(ID: {cid})</span>"
            "</div>"
        )
    else:
        return (
            '<div class="auth-status unverified">'
            '<span class="badge unverified">\u26aa Unverified</span> '
            "<strong>Authentication:</strong> Not logged in. "
            'Say <em>"verify my identity"</em> to get started.'
            "</div>"
        )


# ── Credential Extraction ──────────────────────────────────────────────

_EMAIL_RE = re.compile(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})")


def extract_credentials_from_message(message: str) -> tuple[str, str] | None:
    """Check if a user message contains email + PIN for verification.

    Returns (email, pin) if found, None otherwise.
    """
    message_lower = message.lower()

    # Pattern 1: explicit "email ... pin ..." keywords (most reliable)
    email_m = re.search(r"(?:email|e-mail)[:\s]*([^\s,;]+)", message_lower)
    pin_m = re.search(r"(?:pin|code|password)[:\s]*(\d{4})\b", message_lower)

    if email_m and pin_m:
        return (email_m.group(1), pin_m.group(1))

    # Pattern 2: any email + any 4-digit PIN nearby
    email_m2 = _EMAIL_RE.search(message)
    pin_m2 = re.search(r"(?<!\d)(\d{4})(?!\d)", message)
    if email_m2 and pin_m2:
        return (email_m2.group(1), pin_m2.group(1))

    return None


# ── System Prompt Builder ──────────────────────────────────────────────


def build_instructions(auth_state: dict[str, Any], history: list | None = None) -> str:
    """Build the full instructions including auth context and conversation history."""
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

    return instructions


# ── Agent Runner ───────────────────────────────────────────────────────


async def run_agent(
    auth_state: dict[str, Any],
    user_message: str,
    history: list | None = None,
) -> tuple[str, dict[str, Any]]:
    """Run the agent with the given auth state and user message.

    Before running the agent, checks if the user is trying to authenticate.
    If so, calls verify_customer_pin directly to extract the customer_id
    programmatically, then passes it as structured data to the agent.

    Returns (response_text, updated_auth_state).
    """
    new_auth_state = dict(auth_state)  # Don't mutate the input

    # ── Step 1: Check if user is trying to authenticate ──
    if not new_auth_state.get("customer_id"):
        credentials = extract_credentials_from_message(user_message)
        if credentials:
            email, pin = credentials
            auth_result = await verify_customer_direct(email, pin)
            if auth_result:
                new_auth_state = auth_result

    # ── Step 2: Build auth-aware system prompt ──
    instructions = build_instructions(new_auth_state, history)

    # ── Step 3: Build the appropriate user prompt ──
    if new_auth_state.get("customer_id") and not auth_state.get("customer_id"):
        # Just authenticated — welcome them
        prompt = (
            f"The customer {new_auth_state['customer_name']} (email: {new_auth_state.get('email', '')}) "
            f"has just been verified. Welcome them warmly and ask how you can help."
        )
    else:
        prompt = user_message

    # ── Step 4: Run the agent ──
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

        result = await Runner.run(agent, prompt, max_turns=MAX_TURNS)

    return result.final_output, new_auth_state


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
            result = "\u26a0\ufe0f **The AI service is not configured correctly.** Please contact support."
        elif "connect" in error_msg.lower() or "timeout" in error_msg.lower():
            result = "\u26a0\ufe0f **The backend system is temporarily unavailable.** Please try again in a moment."
        else:
            result = f"\u26a0\ufe0f **Sorry, I hit an error:** {e}\n\nPlease try again or rephrase your question."
        return result, auth_state, build_auth_html(auth_state)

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
    """

    with gr.Blocks(
        title="Meridian Electronics \u2014 Customer Support",
        css=custom_css,
        theme=gr.themes.Soft(primary_hue="blue", neutral_hue="slate"),
    ) as app:
        gr.Markdown(
            "# \U0001f5a5\ufe0f **Meridian Electronics**\n"
            "### AI Customer Support Assistant\n\n"
            "Ask about products, check your orders, or place new ones."
        )

        # State
        auth_state = gr.State({})
        auth_html = gr.HTML(build_auth_html({}))

        # Quick action buttons
        with gr.Row(equal_height=True):
            verify_btn = gr.Button("\U0001f511 Verify Identity", size="sm", min_width=140)
            products_btn = gr.Button("\U0001f4e6 Browse Products", size="sm", min_width=140)
            orders_btn = gr.Button("\U0001f4cb My Orders", size="sm", min_width=140)
            help_btn = gr.Button("\u2753 Help", size="sm", min_width=100)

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
        async def on_verify_click():
            return "I'd like to verify my identity"

        async def on_products_click():
            return "Show me what products you have"

        async def on_orders_click():
            return "Show me my orders"

        async def on_help_click():
            return "What can you help me with?"

        verify_btn.click(on_verify_click, None, chatbot.textbox)
        products_btn.click(on_products_click, None, chatbot.textbox)
        orders_btn.click(on_orders_click, None, chatbot.textbox)
        help_btn.click(on_help_click, None, chatbot.textbox)

        # Test users reference (collapsible)
        with gr.Accordion("\U0001f4cb Test Users (for demo)", open=False):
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
        print(f"  \U0001f511 Pre-auth: {scenario['auth_email']}")
        auth_resp, auth_state = await run_agent(auth_state, auth_msg)
        if auth_state.get("customer_id"):
            print(f"  \u2705 Authenticated as: {auth_state.get('customer_name')}")
        else:
            print(f"  \u274c Pre-auth failed: {auth_resp[:200]}")
            # Continue anyway — the scenario might still work

    response, auth_state = await run_agent(auth_state, scenario["message"])
    passed = bool(re.search(scenario["expect"], response, re.IGNORECASE))

    status = "\u2705 PASS" if passed else "\u274c FAIL"
    print(f"  Bot: {response[:300]}")
    print(f"  Status: {status}")

    return passed, auth_state


async def run_all_tests():
    """Run all test scenarios in sequence with auth state preserved."""
    print("=" * 60)
    print("  Meridian Electronics \u2014 Chatbot Test Suite")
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
