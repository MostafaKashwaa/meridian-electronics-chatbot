---
title: Meridian Electronics Customer Support Chatbot
emoji: 🤖
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 5.23.3
app_file: app.py
pinned: false
---

# Meridian Electronics Customer Support Chatbot

An AI-powered chatbot for Meridian Electronics that handles customer inquiries — checking product availability, placing orders, looking up order history, and authenticating customers.

## Architecture

- **Frontend**: Gradio chat interface
- **Agent**: OpenAI Agents SDK with GPT-4.1-mini (cost-effective flash tier)
- **Backend**: MCP server for order management (provided by Meridian's backend team)
- **Transport**: Streamable HTTP bridged to stdio via a local proxy

## Setup

1. Clone the repo
2. Copy `.env.example` to `.env` and add your `OPENAI_API_KEY`
3. Install dependencies: `pip install -r requirements.txt`
4. Run: `python app.py`

## Test Customers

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

## Features

- Customer authentication via email + PIN
- Product browsing, searching, and details
- Order history and order status
- Order placement
- Session-based auth state
