# 🖥️ Meridian Electronics — AI Customer Support Chatbot

An AI-powered customer support chatbot for **Meridian Electronics**, a computer products retailer. Built as part of the AI Engineer Capstone Assessment.

## 🚀 Quick Start

```bash
# Clone and set up
git clone <repo>
cd meridian-chatbot

# Install dependencies (uses uv for speed)
uv sync

# Set your OpenAI API key
cp .env.example .env
# Then edit .env and add your OPENAI_API_KEY

# Run the chatbot UI
uv run python gradio_app.py

# Or run tests
uv run python gradio_app.py --test
```

## 🏗️ Architecture

```
┌─────────────────────────────────────────────┐
│              Gradio Chat UI                  │
│  (Browser — deployed on HuggingFace Spaces)  │
└──────────────────┬──────────────────────────┘
                   │ user message + auth state
┌──────────────────▼──────────────────────────┐
│           Chatbot Agent (gradio_app.py)       │
│  - OpenAI Agents SDK agent                   │
│  - gpt-4o-mini (cost-effective ~$0.15/M tok)│
│  - Auth state tracking via session           │
│  - Conversation memory                       │
└──────┬──────────────────────────┬───────────┘
       │ MCPServerStdio (stdio)   │ Tool results
┌──────▼──────────────────────────┴───────────┐
│        MCP Proxy Server (mcp_proxy_server.py) │
│  FastMCP — bridges stdio → Streamable HTTP   │
└──────────────────┬──────────────────────────┘
                   │ HTTP (Streamable HTTP transport)
┌──────────────────▼──────────────────────────┐
│     Remote MCP Server (backend team)         │
│  8 tools: list_products, get_product,        │
│  search_products, get_customer,              │
│  verify_customer_pin, list_orders,           │
│  get_order, create_order                     │
└─────────────────────────────────────────────┘
```

### Why the proxy layer?

The backend MCP server uses **Streamable HTTP** transport. The OpenAI Agents SDK (`MCPServerStdio`) expects stdio transport. A lightweight FastMCP proxy bridges the two — we run it as a subprocess that the SDK's stdio client can talk to, and it makes HTTP calls to the remote server.

## 🛠️ MCP Tools Available

| Tool | Purpose |
|------|---------|
| `list_products` | Browse inventory by category/availability |
| `get_product` | Get detailed product info by SKU |
| `search_products` | Free-text search across products |
| `verify_customer_pin` | Authenticate customer via email + 4-digit PIN |
| `get_customer` | Look up customer details by UUID |
| `list_orders` | View order history (by customer, filtered by status) |
| `get_order` | Get full order details including line items |
| `create_order` | Place a new order |

## 🔑 Test Customers

| Email | PIN |
|-------|-----|
| donaldgarcia@example.net | 7912 |
| michellejames@example.com | 1520 |
| laurahenderson@example.org | 1488 |
| spenceamanda@example.org | 2535 |
| glee@example.net | 4582 |
| williamsthomas@example.net | 4811 |
| justin78@example.net | 9279 |
| jason31@example.com | 1434 |
| samuel81@example.com | 4257 |
| williamleon@example.net | 9928 |

## 🧪 Supported Workflows

1. **Browse products** — "What monitors do you have?"
2. **Search products** — "Search for mechanical keyboard"
3. **Authenticate** — "Verify my identity: email donaldgarcia@example.net, pin 7912"
4. **Check orders** — "Show me my orders" (requires auth)
5. **Order details** — "Tell me about my last order" (requires auth)
6. **Place order** — "Place an order for 2 of MON-0054" (requires auth)
7. **Failed auth** — Wrong PIN → clear error, re-prompt

## 📦 Deployment

### HuggingFace Spaces

The app is deployed on HuggingFace Spaces. The `requirements.txt` includes pinned
dependencies for reproducibility.

To deploy your own:
1. Create a new Space on huggingface.co (Gradio SDK)
2. Set `OPENAI_API_KEY` in Space secrets
3. Push code — the Space auto-builds

## 🔮 What I'd Improve With More Time

- **Richer auth flow** — Capture tool-call results directly instead of parsing agent text output
- **Longer conversation memory** — Pass full history to the agent for multi-turn context
- **Rate limiting** — Protect the MCP server from rapid-fire calls
- **Analytics dashboard** — Track common questions, success rates, costs per conversation
- **Human handoff** — Escalate to a human agent when the chatbot can't resolve an issue
- **Better UI** — Next.js app with streaming responses, typing indicators, suggested replies
- **Test suite** — Automated pytest tests with mocked MCP server

## 📜 License

Assessment project — not for production use without security review.
