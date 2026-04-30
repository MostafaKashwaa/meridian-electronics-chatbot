# MCP Server — Reference Documentation

> **URL**: `https://order-mcp-74afyau24q-uc.a.run.app/mcp`
> **Transport**: Streamable HTTP (JSON-RPC 2.0)
> **Last explored**: 2026-04-29

---

## 1. TRANSPORT PROTOCOL

The MCP server speaks **JSON-RPC 2.0 over HTTP POST**. Every request needs:

```
POST /mcp
Content-Type: application/json
Accept: application/json

{"jsonrpc":"2.0","id":<number>,"method":"<method>","params":{...}}
```

Two methods matter:
- `"tools/list"` — discover available tools
- `"tools/call"` — invoke a tool by name with arguments

Response shape:
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "content": [{"type": "text", "text": "<formatted string>"}],
    "structuredContent": {"result": "<same string>"},
    "isError": false
  }
}
```

On error:
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "content": [{"type": "text", "text": "Error executing tool <name>: <message>"}],
    "isError": true
  }
}
```

---

## 2. TOOL CATALOG

### 2.1 `list_products` — Browse Inventory

| Property | Detail |
|----------|--------|
| **Purpose** | List products with optional category/active filters |
| **Use cases** | "What monitors do you have?", "Show me all keyboards", "What's in stock?" |

**Arguments:**
| Param | Type | Required | Default | Notes |
|-------|------|----------|---------|-------|
| `category` | string | No | `null` | Exact match: `"Monitors"`, `"Computers"`, `"Accessories"`, `"Networking"`, `"Printers"` |
| `is_active` | boolean | No | `null` | `true` = in-stock only, `false` = inactive only |

**Returns:** Formatted text with one product per line:
```
[MON-0051] 24-inch Monitor - Model A
  Category: Monitors | Price: $234.52 | Stock: 78 units
```

**Inventory summary:**
| Category | Count |
|----------|-------|
| Computers | 50 products |
| Monitors | 40 products |
| Accessories | ? |
| Networking | ? |
| Printers | ? |
| **Total (no filter)** | **200 products** |

---

### 2.2 `get_product` — Single Product Detail

| Property | Detail |
|----------|--------|
| **Purpose** | Get full details for one product by SKU |
| **Use cases** | "Tell me more about MON-0051", "What's the price of this item?" |

**Arguments:**
| Param | Type | Required | Notes |
|-------|------|----------|-------|
| `sku` | string | **Yes** | e.g. `"MON-0051"` |

**Errors:** `ProductNotFoundError` if SKU doesn't exist.

---

### 2.3 `search_products` — Free-Text Search

| Property | Detail |
|----------|--------|
| **Purpose** | Search products by name/description (case-insensitive, partial match) |
| **Use cases** | "Do you have mechanical keyboards?", "I need a gaming laptop" |

**Arguments:**
| Param | Type | Required | Notes |
|-------|------|----------|-------|
| `query` | string | **Yes** | Partial match, any substring |

**Example:** `"keyboard"` → 10 results (Wireless Keyboard ×5, Mechanical Keyboard ×5).

---

### 2.4 `verify_customer_pin` — Authenticate Customer

| Property | Detail |
|----------|--------|
| **Purpose** | Verify customer identity with email + 4-digit PIN |
| **Use cases** | Login, pre-order authentication, "who am I?" |

**Arguments:**
| Param | Type | Required | Notes |
|-------|------|----------|-------|
| `email` | string | **Yes** | Customer email |
| `pin` | string | **Yes** | 4-digit PIN (always pass as string) |

**Success response:**
```
✓ Customer verified: Donald Garcia
Customer ID: 41c2903a-f1a5-47b7-a81d-86b50ade220f
Email: donaldgarcia@example.net
Role: admin
```

**Error:** `"Customer not found or PIN incorrect"` — happens for wrong PIN or unknown email (same message, no distinction — good for security).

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

---

### 2.5 `get_customer` — Customer Lookup by ID

| Property | Detail |
|----------|--------|
| **Purpose** | Get customer info by UUID |
| **Use cases** | Look up shipping address, check customer role |

**Arguments:**
| Param | Type | Required | Notes |
|-------|------|----------|-------|
| `customer_id` | string | **Yes** | UUID format (e.g. from `verify_customer_pin`) |

**Errors:** `CustomerNotFoundError`.

---

### 2.6 `list_orders` — Order History

| Property | Detail |
|----------|--------|
| **Purpose** | List orders with optional customer/status filters |
| **Use cases** | "Where's my order?", "Show me my order history" |

**Arguments:**
| Param | Type | Required | Default | Notes |
|-------|------|----------|---------|-------|
| `customer_id` | string | No | `null` | **Must be UUID** (not "CUST-0001") |
| `status` | string | No | `null` | `draft`, `submitted`, `approved`, `fulfilled`, `cancelled` |

**Example result:**
```
Found 3 orders:

Order ID: b7b2d283-3727-41c7-adf0-fe1c24da0fc1
  Status: draft | Payment: pending
  Total: $1011.79 USD
  Created: 2026-04-29

Order ID: e56d6652-d47a-4e99-bf9d-5bb8cdb9b0cf
  Status: fulfilled | Payment: paid
  Total: $16522.44 USD
  Created: 2026-04-29
```

⚠️ **Important:** `customer_id` must be a real UUID. The brief mentions customer IDs like "CUST-0001" but the MCP server expects UUIDs. You get UUIDs from `verify_customer_pin`.

---

### 2.7 `get_order` — Order Detail

| Property | Detail |
|----------|--------|
| **Purpose** | Get full order details including line items |
| **Use cases** | "What's in my order?", "What did I buy?" |

**Arguments:**
| Param | Type | Required | Notes |
|-------|------|----------|-------|
| `order_id` | string | **Yes** | UUID (from `list_orders`) |

**Errors:** `OrderNotFoundError`.

---

### 2.8 `create_order` — Place New Order

| Property | Detail |
|----------|--------|
| **Purpose** | Create a new order with line items |
| **Use cases** | "Order 2 of MON-0051 for me" |

**Arguments:**
| Param | Type | Required | Notes |
|-------|------|----------|-------|
| `customer_id` | string | **Yes** | UUID (from `verify_customer_pin`) |
| `items` | array | **Yes** | Each item: `{sku, quantity, unit_price, currency}` |

**Item schema:**
```json
{
  "sku": "MON-0051",
  "quantity": 2,
  "unit_price": "234.52",
  "currency": "USD"
}
```

**Errors:**
- `CustomerNotFoundError` — bad customer_id
- `ProductNotFoundError` — bad SKU
- `InsufficientInventoryError` — quantity > stock

**Notes:**
- Order starts in `"submitted"` status with `"pending"` payment
- Inventory is auto-decremented atomically
- All constraints validated before commit (atomic)

---

## 3. KEY WORKFLOWS

### Workflow A: Browse & Buy (unauthenticated → authenticated)

```
1. Customer: "What monitors do you have under $300?"
   → LLM calls list_products(category="Monitors")
   → Chatbot shows matching monitors

2. Customer: "I want to order MON-0054, quantity 2"
   → LLM recognizes need for authentication
   → Chatbot: "I'll need to verify your identity first. What's your email and PIN?"

3. Customer: "donaldgarcia@example.net / 7912"
   → LLM calls verify_customer_pin(email="...", pin="7912")
   → Chatbot stores customer_id in session state
   → LLM calls get_product(sku="MON-0054") for price
   → LLM calls create_order(customer_id, items=[{sku:"MON-0054", quantity:2, ...}])
   → Chatbot: "Order placed! Your order ID is ..."
```

### Workflow B: Order Lookup

```
1. Customer: "Where's my order?"
   → Chatbot: "Let me verify your identity first..."
2. Customer provides email + PIN
   → verify_customer_pin → get customer_id
   → list_orders(customer_id) → show list
3. Customer: "Show me details of the last one"
   → get_order(order_id) → show line items
```

### Workflow C: Failed Auth

```
1. Customer: "Order something for me"
   → Chatbot asks for email + PIN
2. Customer provides wrong PIN
   → verify_customer_pin returns error
   → Chatbot: "That didn't match. Want to try again?"
   → Don't lock out — just re-prompt (matching the test data behavior)
```

---

## 4. ERROR PATTERNS (IMPORTANT)

| Scenario | Error message | How to handle |
|----------|---------------|---------------|
| Wrong PIN / unknown email | `"Customer not found or PIN incorrect"` | Re-prompt, don't distinguish |
| Bad product SKU | `"ProductNotFoundError: ..."` | Suggest `search_products` instead |
| Bad customer UUID | `"CustomerNotFoundError: ..."` | Re-authenticate |
| Bad order UUID | `"OrderNotFoundError: ..."` | Re-run `list_orders` |
| Quantity > stock | `"InsufficientInventoryError: ..."` | Tell customer max available |
| Non-UUID customer_id | `"invalid input syntax for type uuid"` | Use UUID from `verify_customer_pin` |

---

## 5. DESIGN IMPLICATIONS FOR THE CHATBOT

1. **Always get the UUID from `verify_customer_pin`** — never hardcode or guess customer IDs
2. **Always get the price from `get_product` before ordering** — don't trust the LLM or user to provide prices
3. **Session state pattern**: After auth, store `customer_id` in Gradio session so customer doesn't re-enter PIN for every message
4. **Tool call chaining**: Many workflows are 2-3 tool calls (auth → lookup → action). The LLM needs to see all tool results in the conversation loop
5. **The server returns plain text** — the chatbot's job is to make it conversational and friendly
6. **No pagination**: `list_products()` returns all 200 at once. May need to truncate for the LLM context window
