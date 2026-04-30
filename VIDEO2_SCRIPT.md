

---

# 🎬 Video 2 — Mid-Point Check-In Script

## Meridian Electronics — AI Customer Support Chatbot

---

**[0:00–0:15 — OPENING]**

> "Hi, this is my mid-point check-in for the Meridian Electronics chatbot. The core chatbot is working end-to-end — I can browse products, authenticate customers, look up orders, and place orders entirely through natural language."

---

**[0:15–0:45 — WHAT'S BEEN DONE]**

> "Here's what I built so far. I have a Python chatbot that uses the OpenAI Agents SDK as the MCP client. It connects to the backend's MCP server through a proxy — since the server uses Streamable HTTP transport and the SDK expects stdio, I built a small FastMCP proxy to bridge them."
>
> "Under the hood, the agent discovers 8 tools at startup — listing products, searching inventory, verifying customers by email and PIN, looking up order history, and placing new orders. It uses `gpt-4o-mini` for the LLM, which is cost-effective at about $0.15 per million input tokens."
>
> "The UI is Gradio for now — it gives me a functional chat interface I can deploy immediately. The agent maintains authentication state within a session so customers don't need to re-verify on every message."

---

**[0:45–1:15 — SHOW DONALD]**

> "Let me show you the key workflows. I'll demonstrate the CLI test mode — it runs through the complete customer journey."

> ***(screen recording starts — show terminal running test)***

> "First, product browsing. I ask 'What monitors do you have?' and the agent calls `list_products` with the Monitors category — returns clean results showing product codes, names, and prices."
>
> "Then authentication. I say 'Verify my identity: email donaldgarcia@example.net, pin 7912.' The agent calls `verify_customer_pin`, and returns the customer name and ID. From that point on, the agent knows who I am."
>
> "Then order lookup — 'Show my orders.' It calls `list_orders` with the customer ID and returns any draft, submitted, or fulfilled orders."
>
> "And if I try a wrong PIN — 'pin 0000' — it returns a clear error message asking me to try again, without exposing any backend details."

---

**[1:15–1:40 — WHAT REMAINS]**

> "What's left for the final phase: First, I need to harden the production readiness — better error handling for edge cases like when the MCP server is down, and making sure the authentication flow is airtight. Second, I'll deploy this to HuggingFace Spaces so the team can try it live. Third, I need to test all 10 test customers from the brief and capture screenshots of the key workflows."
>
> "Then I'll record the final presentation video walking through everything end-to-end."

---

**[1:40–1:50 — CLOSE]**

> "The core is working. The agent handles product browsing, customer authentication, order lookup, and order placement. The next phase is about making it production-ready and deployable. Back to work — I'll see you at the final presentation. Thanks."

---

## Notes for Recording

- **Keep it under 2 minutes** — the mid-point video should be concise
- **Show the terminal** — seeing actual API calls and responses is more convincing than slides
- **Mention the architecture decisions** — shows you thought about trade-offs (MCP proxy, gpt-4o-mini over Gemini)
- **Don't over-explain** — just show it works and what's next


