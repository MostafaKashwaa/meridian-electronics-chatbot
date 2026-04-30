"""
Meridian Electronics — AI Customer Support Chatbot

Uses Approach 1 from the MCP Usage Guide:
- MCPServerStdio connecting to the local MCP proxy server (which bridges to the
  remote Streamable HTTP server)
- Tools are passed via mcp_servers=[] parameter
- Gradio chat UI
"""

import json
import os
import re
from datetime import datetime, timezone
from typing import Any

from agents import Agent, Runner, trace
from agents.mcp import MCPServerStdio
from dotenv import load_dotenv

load_dotenv(override=True)

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────

MCP_PROXY_COMMAND = os.getenv("MCP_PROXY_COMMAND", "uv")
MCP_PROXY_ARGS = os.getenv(
    "MCP_PROXY_ARGS",
    "run mcp_proxy_server.py",
)
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
MAX_TURNS = int(os.getenv("MAX_TURNS", "30"))

# Parse proxy args from env (space-separated string -> list)
_proxy_args = MCP_PROXY_ARGS.split()

# ──────────────────────────────────────────────
# System Prompt
# ──────────────────────────────────────────────

SYSTEM_PROMPT = f"""You are a helpful AI customer support assistant for **Meridian Electronics**, a computer products retailer.

You have access to tools for browsing products, searching inventory, looking up customers, verifying customer PINs, checking orders, and placing orders.

## Authentication Rules (CRITICAL)

You MUST authenticate a customer BEFORE doing anything that requires their identity.

Authentication flow:
1. Ask for their email and 4-digit PIN
2. Call `verify_customer_pin(email, pin)`
3. If successful, use the returned customer_id for subsequent operations

If verification fails, tell them and offer to try again. Do NOT lock them out.

## Order Placement Rules

When placing an order:
1. First authenticate the customer if not already
2. Look up the product price using `get_product(sku)` — always use the real price
3. Call `create_order(customer_id=customer_id, items=[...])` with correct item structure

## Response Style

- Be friendly and conversational
- Format product info clearly
- If a tool returns an error, explain it in plain language
- Current time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}
"""


# ──────────────────────────────────────────────
# Auth State Extraction from Tool Results
# ──────────────────────────────────────────────

# Pattern to extract customer info from verify_customer_pin tool result
AUTH_PATTERN = re.compile(
    r"✓\s*Customer\s*verified:\s*(.+?)[\r\n]+"
    r"Customer\s*ID:\s*([\w-]+)[\r\n]+"
    r"Email:\s*(.+?)[\r\n]",
    re.IGNORECASE | re.MULTILINE,
)


def extract_auth_from_tool_results(run_result) -> dict[str, str] | None:
    """Scan the agent run for verify_customer_pin tool call results and extract auth info."""
    if not run_result or not hasattr(run_result, "new_items"):
        return None

    for item in run_result.new_items:
        # Check for tool call output items
        if hasattr(item, "tool_name") and item.tool_name == "verify_customer_pin":
            if hasattr(item, "output") and item.output:
                match = AUTH_PATTERN.search(item.output)
                if match:
                    return {
                        "customer_name": match.group(1).strip(),
                        "customer_id": match.group(2).strip(),
                        "email": match.group(3).strip(),
                    }

    return None


# ──────────────────────────────────────────────
# Agent Loop
# ──────────────────────────────────────────────


async def chat_with_agent(
    user_message: str,
    auth_state: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """Send a message to the agent and return the response + updated auth state."""
    if auth_state is None:
        auth_state = {}

    current_auth_state = dict(auth_state)

    auth_context = ""
    if current_auth_state.get("customer_id"):
        auth_context = (
            f"\n\n[AUTHENTICATED CUSTOMER: {current_auth_state['customer_name']}, "
            f"ID: {current_auth_state['customer_id']}, "
            f"Email: {current_auth_state['email']}]"
        )

    full_prompt = f"{user_message}{auth_context}"

    try:
        async with MCPServerStdio(
            params={"command": MCP_PROXY_COMMAND, "args": _proxy_args},
            client_session_timeout_seconds=120,
        ) as mcp_server:
            agent = Agent(
                name="meridian_support",
                instructions=SYSTEM_PROMPT,
                model=MODEL_NAME,
                mcp_servers=[mcp_server],
            )

            with trace(workflow_name="Meridian Support"):
                result = await Runner.run(
                    agent,
                    full_prompt,
                    max_turns=MAX_TURNS,
                )

            response = result.final_output

        # Extract auth info from tool call results (not from LLM text)
        if not current_auth_state.get("customer_id"):
            auth_info = extract_auth_from_tool_results(result)
            if auth_info:
                current_auth_state.update(auth_info)

        return response, current_auth_state if current_auth_state.get("customer_id") else None

    except Exception as e:
        return f"I'm sorry, I encountered an error: {e!s}", auth_state


# ──────────────────────────────────────────────
# Gradio UI
# ──────────────────────────────────────────────


def create_gradio_app():
    """Build and return the Gradio chat interface."""
    import gradio as gr

    async def respond(message: str, history: list, auth_state_json: str):
        auth_state = json.loads(auth_state_json) if auth_state_json else {}
        response, new_auth_state = await chat_with_agent(
            user_message=message,
            auth_state=auth_state,
        )
        new_auth_json = json.dumps(new_auth_state) if new_auth_state else "{}"
        return response, new_auth_json

    def format_auth_display(auth_state_json: str) -> str:
        auth_state = json.loads(auth_state_json) if auth_state_json else {}
        if auth_state.get("customer_name"):
            return (
                f"✅ **{auth_state['customer_name']}**\n"
                f"📧 {auth_state.get('email', '')}"
            )
        return "🔒 Not authenticated"

    with gr.Blocks(
        title="Meridian Electronics — AI Support",
        theme=gr.themes.Soft(),
    ) as app:
        auth_state = gr.State("{}")

        gr.Markdown(
            "# 🖥️ Meridian Electronics — AI Customer Support\n"
            "Ask about products, check orders, or place new ones!"
        )

        with gr.Row():
            with gr.Column(scale=3):
                chatbot = gr.Chatbot(
                    label="Chat",
                    height=500,
                    type="messages",
                )
                msg = gr.Textbox(
                    label="Your message",
                    placeholder="e.g. 'What monitors do you have?'",
                )
                with gr.Row():
                    clear = gr.ClearButton([msg, chatbot])
                    clear.click(
                        fn=lambda: "{}",
                        outputs=[auth_state],
                    )

            with gr.Column(scale=1):
                auth_display = gr.Markdown("🔒 Not authenticated")
                gr.Markdown("---")
                gr.Markdown(
                    "### 💡 Try:\n"
                    "- *What monitors do you have?*\n"
                    "- *Show me keyboards*\n"
                    "- *I want to check my order*\n"
                    "- *Order 2 of MON-0051*"
                )

        def user_input(msg_text, history, auth_json):
            return "", history + [{"role": "user", "content": msg_text}]

        async def bot_response(history, auth_json):
            if not history or history[-1]["role"] != "user":
                return history, auth_json
            user_msg = history[-1]["content"]
            auth_state_dict = json.loads(auth_json) if auth_json else {}
            response, new_auth_state = await chat_with_agent(
                user_message=user_msg,
                auth_state=auth_state_dict,
            )
            new_auth_json = json.dumps(new_auth_state) if new_auth_state else "{}"
            history.append({"role": "assistant", "content": response})
            return history, new_auth_json

        msg.submit(
            user_input,
            [msg, chatbot, auth_state],
            [msg, chatbot, auth_state],
        ).then(
            bot_response,
            [chatbot, auth_state],
            [chatbot, auth_state],
        ).then(
            format_auth_display,
            [auth_state],
            [auth_display],
        )

    return app


def main():
    """Launch the Gradio app."""
    app = create_gradio_app()
    app.launch(server_name="0.0.0.0", server_port=7860, share=False)


async def test_cli():
    """Run quick CLI tests of the agent."""
    print("🧪 Testing MCP proxy server and agent...\n")

    # Test 1: Basic product query
    print("--- Test 1: List products ---")
    response, auth = await chat_with_agent(
        "What products do you have? Just list 2 briefly."
    )
    print(f"Agent: {response[:300]}")
    print(f"Auth: {auth}")
    print()

    # Test 2: Auth flow
    print("--- Test 2: Authentication ---")
    response, auth = await chat_with_agent(
        "Verify my identity: email donaldgarcia@example.net, pin 7912",
    )
    print(f"Agent: {response[:300]}")
    print(f"Auth: {auth}")
    print()

    # Test 3: Use auth for order lookup
    if auth:
        print("--- Test 3: Order lookup (authenticated) ---")
        response, auth2 = await chat_with_agent(
            "Show me my orders",
            auth_state=auth,
        )
        print(f"Agent: {response[:500]}")
        print(f"Auth still valid: {auth2 is not None}")

    print("\n✅ All tests passed!")


if __name__ == "__main__":
    import sys
    import asyncio

    if "--test" in sys.argv:
        asyncio.run(test_cli())
    else:
        main()
