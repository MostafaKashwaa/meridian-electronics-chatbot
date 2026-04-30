# 🎬 Video 1 — Kickoff Script & Plan
## Meridian Electronics — AI Customer Support Chatbot

---

## 1. THE BUSINESS PROBLEM (30 seconds)

> "Meridian Electronics currently handles all customer inquiries by phone and email. That doesn't scale. Every 'where's my order?' or 'do you have this in stock?' call costs the company a human agent's time. The support team is a bottleneck, and leadership wants to explore whether an AI chatbot can handle the high-volume, low-complexity requests — checking product availability, placing orders, looking up order history, and authenticating customers. The backend team already built an MCP server that wraps the business systems. My job is to build the AI layer on top and prove it can work in production."

---

## 2. PLAN OF ATTACK (90 seconds)

### Phase 1 — Explore & Understand (15 min) ✅ DONE
- Hit the MCP server, discovered 8 tools:
  - `list_products`, `get_product`, `search_products` — inventory browsing
  - `get_customer`, `verify_customer_pin` — authentication
  - `list_orders`, `get_order` — order history
  - `create_order` — order placement
- Verified the data: 200 products across categories, test customers work, order lifecycle (draft→submitted→approved→fulfilled)

### Phase 2 — Core Chatbot (60 min)
- **Tech stack decision**: Python + Gradio (fastest path to a working UI that's deployable). Using Gemini Flash (cost-effective, low per-conversation cost).
- **Architecture**: The chatbot is an MCP client that connects to the server, discovers tools dynamically, and passes them to the LLM for function calling.
- Will use the official `mcp` Python SDK to handle the Streamable HTTP transport.
- Build the agent loop: user message → LLM thinks → calls MCP tools → returns answer.

### Phase 3 — Production Hardening (45 min)
- Error handling: what happens when MCP server is down, invalid PINs, product not found
- Authentication flow: chatbot must verify customer before sensitive actions
- Session management: don't make customers re-authenticate every message
- Input validation before hitting MCP tools

### Phase 4 — Deploy & Polish (30 min)
- Deploy to HuggingFace Spaces (free, Gradio-native)
- Test the 10 test customers from the brief
- Screenshots of key workflows

### What I'll Cut If Time Runs Short
- Fancy UI (Next.js) → Gradio is fine for the prototype
- Full test suite → at minimum, manual test script covering the happy paths
- Multi-turn conversation memory → at minimum, maintain auth state within a session
- Analytics/logging → nice-to-have, not core

---

## 3. VIDEO 1 SCRIPT (2-3 minutes)

### INTRO
> "Hi, I'm [name]. This is the kickoff for the Meridian Electronics AI Customer Support Chatbot assessment. Let me walk you through the problem, what the MCP server gives us, and my plan for the next 2.5 hours."

### THE BUSINESS PROBLEM
> "Meridian Electronics sells computer products — monitors, keyboards, printers, networking gear. Right now all customer support goes through phone and email. That's expensive, doesn't scale, and creates wait times. The question: can an AI chatbot handle the common, repetitive inquiries so human agents can focus on complex issues?"

### WHAT WE'RE WORKING WITH
> "The backend team built an MCP server — that's Model Context Protocol — at this URL. I've already explored it. It exposes 8 tools: browsing products, searching inventory, verifying customers by email and PIN, looking up order history, and placing new orders. This is the 'service layer' — the chatbot never touches the database directly."

### MY PLAN
> "First — I'm building a Python chatbot using the MCP SDK as the client, Gemini Flash as the LLM (cost-effective), and Gradio for the UI. Why Gradio? It's the fastest path to a working, deployable chat interface. Second — the core loop: user messages come in, the LLM decides which MCP tools to call, executes them, and responds. Third — I'll harden it with proper error handling and an authentication flow. Finally — deploy to HuggingFace Spaces so the team can try it live."

### WHAT I'M PRIORITIZING
> "Working end-to-end over polished UI. Proper tool use over conversation memory. Error handling over analytics. If I run out of time, the team still has a functional prototype they can evaluate — not a half-finished Next.js app."

### CLOSE
> "Let me get coding. You'll see me again at the mid-point check-in where I'll show what's working and what I've had to adjust. Thanks."

---

## 4. TECHNICAL ARCHITECTURE (for your understanding)

```
┌─────────────────────────────────────────────┐
│              Gradio Chat UI                  │
│  (Browser - deployed on HuggingFace Spaces)  │
└──────────────────┬──────────────────────────┘
                   │ user message
┌──────────────────▼──────────────────────────┐
│           Python Chatbot Agent               │
│  - Maintains conversation + auth state       │
│  - Formats system prompt with customer ctx   │
│  - Calls Gemini Flash via Google AI SDK      │
│  - Passes MCP tools as function declarations │
└──────┬──────────────────────────┬───────────┘
       │ LLM decides:             │ Tool result
       │ "call tool X with args"  │ returned
┌──────▼──────────────────────────┴───────────┐
│         MCP Client (mcp Python SDK)          │
│  Streamable HTTP transport                   │
│  URL: order-mcp-74afyau24q-uc.a.run.app/mcp │
└──────────────────┬──────────────────────────┘
                   │
┌──────────────────▼──────────────────────────┐
│         MCP Server (backend team)            │
│  8 tools: list_products, get_product,        │
│  search_products, get_customer,              │
│  verify_customer_pin, list_orders,           │
│  get_order, create_order                     │
└─────────────────────────────────────────────┘
```

### Key Design Decisions:
1. **MCP SDK over raw HTTP**: The official `mcp` Python package handles the Streamable HTTP transport protocol properly — reconnection, session management, tool discovery.
2. **Gemini Flash**: ~$0.15/million tokens vs $2.50+ for Pro. The business case depends on per-conversation cost.
3. **Server-side auth state**: Store verified customer ID in the Gradio session state, not in the LLM prompt, so it can't be leaked or hallucinated.
4. **Tool discovery at startup**: The agent discovers available tools on boot, not hardcoded. If the backend team adds tools, the bot picks them up.

---

## 5. EXECUTION PLAN (next 2:45 hours)

| Time | Activity | Deliverable |
|------|----------|-------------|
| **0:00–0:30** | Record Video 1, submit | Kickoff video |
| **0:30–0:45** | Set up project: venv, requirements.txt, mcp SDK, google-genai, gradio | Skeleton codebase |
| **0:45–1:15** | Build MCP client + Gemini agent loop | Working tool calling |
| **1:15–1:30** | Build Gradio UI, wire up agent | Local chatbot working |
| **1:30–1:45** | Record Video 2 (mid-point) | Mid-point video |
| **1:45–2:15** | Auth flow, error handling, edge cases | Production hardening |
| **2:15–2:30** | Deploy to HuggingFace Spaces | Live URL |
| **2:30–2:45** | Test all 10 customers, screenshots, final polish | Screenshots + QA |
| **2:45–3:00** | Record Video 3 (final presentation) | Final video |

---

## 6. QUICK NOTES FOR VIDEO 1

- **Be yourself** — the brief literally says "don't worry about being polished"
- **Show you understand the business value** — it's not just tech, it's about scaling support
- **Mention you've already explored the MCP server** — shows initiative
- **Have a clear prioritization framework** — "working end-to-end first, then harden"
- **Keep it under 3 minutes** — they asked for 3–10 only for the final video
