# 🎬 Video 1 — Kickoff Script
## Meridian Electronics AI Customer Support Chatbot

**Duration target:** 2–3 minutes
**Tone:** Confident, conversational, yourself. Don't over-produce it.

---

## TELEPROMPTER SCRIPT

---

### [0:00] — OPENING

> "Hi, I'm Mostafa. This is the kickoff for the Meridian Electronics AI Customer Support Chatbot. I'm going to walk you through the business problem, what the MCP server gives us to work with, and my plan for the next two and a half hours."

---

### [0:25] — THE BUSINESS PROBLEM

> "Meridian Electronics sells computer products — monitors, keyboards, printers, networking gear, accessories. Right now, all customer support goes through phone and email. Every time a customer calls to check stock, or track an order, or ask about a product — a human agent has to handle it. That's expensive, it doesn't scale, and it creates wait times during peak hours."
>
> "The leadership team wants to explore whether an AI chatbot could handle the high-volume, repetitive inquiries. The kinds of things that follow a script anyway — checking product availability, placing orders, looking up order history, authenticating returning customers."
>
> "If this works, it frees up human agents for complex issues and reduces cost-per-interaction. That's the business case."

---

### [1:00] — WHAT WE'RE WORKING WITH

> "The backend team has already built the service layer. They exposed it as an MCP server — that's Model Context Protocol. It's running on Google Cloud Run at this endpoint. I've already pinged it and explored what's available."
>
> "It exposes eight tools. Three for products — list products, get product details, search products. Two for customers — look up a customer by email, verify a PIN. Three for orders — list order history, get order details, and create a new order."
>
> "This is the smart part — the chatbot never touches the database. It calls these tools through the MCP server. Clean separation of concerns. The backend team owns the data layer, we own the AI layer."
>
> "There's about 200 products across categories, and the brief gives us 10 test customers with PINs to verify against."

---

### [1:40] — MY PLAN OF ATTACK

> "Here's how I'm going to structure the next two and a half hours."
>
> "First, the tech stack. Python with the official MCP SDK to handle the Streamable HTTP transport. Gemini Flash as the language model — it's cost-effective, about 15 cents per million tokens, which matters because the business case only works if per-conversation costs are low. And Gradio for the chat interface — it's the fastest path to a working, deployable UI."
>
> "The architecture is an agent loop. A user sends a message through the Gradio chat UI. The agent hands it to Gemini Flash along with the available MCP tools as function declarations. The model decides which tool to call and with what arguments. The agent executes that call against the MCP server and returns the result. Then the model generates a natural language response back to the user."
>
> "Phase one — I've already done it — was exploring the MCP server to understand what tools exist and what data shape they return."
>
> "Phase two is the core build — the MCP client, the Gemini agent loop, and the Gradio UI wired together so a real customer conversation works end to end."
>
> "Phase three is hardening — proper error handling for when the MCP server is down or returns errors, an authentication flow so customers verify with PIN before sensitive actions, and session state so they don't re-authenticate every message."
>
> "Phase four is deployment — I'll push to HuggingFace Spaces because it's free, it's Gradio-native, and the team can try it live immediately."

---

### [2:30] — PRIORITIZATION

> "If I run out of time — which in three hours, realistically, something has to give — here's what I'll cut."
>
> "Fancy UI — Next.js — gone. Gradio is perfectly fine for a prototype."
>
> "A full automated test suite — cut. I'll have a manual test plan covering the 10 customer scenarios from the brief."
>
> "Long conversation memory — I'll keep auth state in the session but I'm not building a multi-turn context system."
>
> "Analytics and logging — nice to have, not core to proving the concept."
>
> "What I will not cut: working tool calls end to end, the auth flow, and live deployment. Those three things prove the concept is viable. The rest is polish."

---

### [2:55] — CLOSE

> "That's the plan. Let me get coding. You'll see me at the mid-point check-in where I'll show what's working, what broke, and what I've had to change on the fly. Thanks."

---

## KEY POINTS TO HIT (cheat sheet)

| # | Point | Why it matters |
|---|-------|---------------|
| 1 | **Business value, not just tech** | Shows you think like an engineer, not just a coder |
| 2 | **Already explored the MCP server** | Demonstrates initiative before recording |
| 3 | **Clear stack decisions with reasons** | Python+MCP SDK+Gemini Flash+Gradio — each has a "why" |
| 4 | **Architecture explanation** | Agent loop, tool calling, clean separation — proves you understand the pattern |
| 5 | **Explicit prioritization** | "I will cut X, I won't cut Y" — shows engineering judgment |
| 6 | **Cost awareness** | Gemini Flash choice tied to business case — the VP will care about this |

---

## PRODUCTION NOTES

- **Don't read this script word-for-word.** Use it as guide rails. It'll sound more natural.
- **Share your screen** and show the MCP server URL or the tools list if you want visual interest.
- **Stand up if that helps your energy.** Sitting is fine too.
- **If you stumble, keep going.** The brief literally says "don't worry about being polished."
- **Watch the clock.** Under 3 minutes is better than over. They can always ask questions later.
