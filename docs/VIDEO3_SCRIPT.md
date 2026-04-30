# Final Video Script — Meridian Electronics Customer Support Chatbot

**Length:** 5-7 minutes
**Audience:** Engineering Manager + VP of Customer Experience

---

## OPENING (30 sec)

> *"Hi, I'm [your name]. I'm presenting the AI customer support chatbot prototype for Meridian Electronics. The business problem is straightforward: Meridian's support team handles every inquiry by phone and email — checking product availability, placing orders, looking up order history. These are high-volume, repetitive tasks that an AI chatbot can handle, freeing human agents for complex issues."*

> *"The backend team built an MCP server that exposes the business systems. My job was the AI layer on top — a chatbot that can use those tools intelligently."*

---

## LIVE DEMO (2-3 min) — Show 3 key scenarios

> *"Let me show you the prototype. I'll walk through three core workflows."*

# ## Scenario 1 — Browse Products (30 sec)

> *"First, browsing products. A customer just wants to see what's available."*

**Type:** `"Show me some products"`

> *"The chatbot returns a list of products organized by category. The agent decides which tool to call — in this case, `list_products` — and formats the response naturally."*

### Scenario 2 — Auth + Order Lookup (1 min)

> *"Now — the critical flow. A returning customer wants to check their order history. This tests authentication."*

**Type:** `"I want to verify my identity. My email is donaldgarcia@example.net, PIN is 7912"`

> *"The chatbot calls `verify_customer_pin`. On success, it shows a verified badge in the UI."*

**Then type:** `"What are my recent orders?"`

> *"The chatbot calls `list_orders` and shows the customer's order history. The authentication state persists across the conversation — they don't need to re-verify every message."*

### Scenario 3 — Search + Place Order (1 min)

> *"Finally, searching for a specific product and placing an order."*

**Type:** `"Do you have any mechanical keyboards in stock?"`

> *"The chatbot calls `search_products` and finds matching items."*

**Then type:** `"I'd like to order one of those"`

> *"The chatbot calls `create_order` with the customer ID and product ID. Order gets created."*

---

## CODE WALKTHROUGH (1-2 min)

> *"Let me walk through the architecture quickly. I made three key design decisions."*

### Decision 1 — MCP via Streamable HTTP (30 sec)

> *"The MCP server uses Streamable HTTP, but the OpenAI Agents SDK only supports stdio transport natively. I built a small proxy server — 40 lines of code — that converts between the two. The proxy connects to the remote MCP server once and exposes the same tools locally via stdio. This let me use the standard `MCPServerStdio` integration without any custom tool-wrapping."*

```python
mcp_server = MCPServerStdio(
    params={"command": "python", "args": ["mcp_proxy_server.py"]},
    client_session_timeout_seconds=120
)
```

### Decision 2 — Authentication Flow (30 sec)

> *"Auth was the most important design decision. When a user provides their email and PIN, the system calls `verify_customer_pin` directly — before the agent runs — and extracts the UUID from the structured tool output. It then injects that verified customer ID into the agent's system prompt. This means the agent never guesses or fabricates a customer ID — it's always grounded in the actual verification result."*

```python
# In verify_customer_direct():
result = _call_mcp_tool_simple("verify_customer_pin", {
    "email": email, "pin": pin
})
# Parse the UUID from the output
customer_id = match.group(1)
```

### Decision 3 — Cost-Effective Model (30 sec)

> *"We used GPT-4.1-mini — the flash/mini tier. Per-conversation cost is roughly $0.001-0.005, which makes the business case viable even at thousands of conversations per day."*

---

## HONEST ASSESSMENT (1 min)

> *"Here's what I'd honestly report to the VP."*

### What works well

> *"The chatbot handles all three core workflows: product browsing, customer verification, and order management. It discovers MCP tools dynamically — if the backend team adds a new tool, it shows up automatically. The authentication state persists within a conversation session. 11 automated tests pass consistently."*

### What are the limitations

> *"First — this is a prototype, not production software. It needs a security review before going live. The API keys are passed as environment variables, but there's no rate limiting, no audit logging, and no guard against prompt injection. A production system would need all three."*

> *"Second — conversation memory is basic. We pass recent messages as text context, but the agent doesn't have true multi-turn memory. It works for the current demo scenarios, but complex conversations could lose track."*

> *"Third — we don't handle authentication failures gracefully yet. If the MCP server is down, the proxy fails, and the user sees an error. A production system would need retry logic and a fallback to human support."*

### What to improve with more time

> *"With another sprint, I'd add proper conversation memory using the OpenAI assistants API or a vector store. I'd implement rate limiting and audit logging. And I'd build a proper error-handling layer so the chatbot degrades gracefully — 'I'm having trouble connecting, let me transfer you to a human agent.'"*

---

## CLOSING (30 sec)

> *"To summarize: the prototype proves that an AI chatbot can handle Meridian's common support workflows — product inquiries, customer authentication, and order management — using the MCP server the backend team already built. The architecture is clean enough that engineering could security-review and deploy it without a rewrite. The per-conversation cost is low enough to be viable at scale."*

> *"My recommendation: invest in the next sprint to harden authentication, add monitoring, and run a limited pilot with a subset of customers. This is ready for evaluation, not for full production — but it shows the path clearly."*

> *"Thank you. Happy to answer questions."*

---

## PRESENTATION TIPS

1. **Before recording**: Have the chatbot running locally (or on HF) and ready to go
2. **Screen setup**: Editor on left (show code), browser with chatbot on right
3. **Test your inputs before recording** so you know the exact responses
4. **If something breaks during demo**: Say "this is why we test — let me show you what happened and how we'd fix it"
5. **Keep it moving**: 5-7 minutes is ideal. Practice once through before recording
