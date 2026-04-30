"""
MCP Proxy Server — bridges remote Streamable HTTP MCP server to local stdio.

This server uses FastMCP to expose the same 8 tools as the remote Meridian
Electronics MCP server, but over stdio transport. This lets the OpenAI Agents
SDK (MCPServerStdio) connect to it seamlessly, as described in the MCP Usage Guide.

Each call creates its own connection to the remote server to avoid cleanup issues.
"""

import os
import sys

from mcp.server.fastmcp import FastMCP

REMOTE_MCP_URL = os.getenv(
    "REMOTE_MCP_URL",
    "https://order-mcp-74afyau24q-uc.a.run.app/mcp",
)


async def _call_remote(tool_name: str, arguments: dict | None = None) -> str:
    """Call a remote MCP tool and return its text content.

    Creates a fresh session per call to avoid shared-state cleanup issues.
    """
    from contextlib import AsyncExitStack
    from mcp.client.streamable_http import streamable_http_client
    from mcp.client.session import ClientSession

    stack = AsyncExitStack()
    try:
        transport_ctx = await stack.enter_async_context(
            streamable_http_client(REMOTE_MCP_URL)
        )
        read_stream, write_stream, get_session_id = transport_ctx
        session = await stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        await session.initialize()

        result = await session.call_tool(tool_name, arguments or {})
        if result.isError:
            error_text = result.content[0].text if result.content else "Unknown error"
            return f"Error: {error_text}"
        return result.content[0].text if result.content else "No result"
    except Exception as e:
        return f"Error calling {tool_name}: {e!s}"
    finally:
        try:
            await stack.aclose()
        except Exception:
            pass  # Ignore cleanup noise


# Create the FastMCP server
mcp = FastMCP("meridian-mcp-proxy")


# --- Tool definitions (mirroring the remote server) ---

@mcp.tool()
async def list_products(
    category: str | None = None,
    is_active: bool | None = None,
) -> str:
    """List products with optional filters for category and active status.

    Args:
        category: Filter by exact category name (e.g. 'Monitors', 'Computers', 'Accessories', 'Networking', 'Printers')
        is_active: Filter by active status — True for in-stock, False for inactive
    """
    args = {}
    if category is not None:
        args["category"] = category
    if is_active is not None:
        args["is_active"] = is_active
    return await _call_remote("list_products", args)


@mcp.tool()
async def get_product(sku: str) -> str:
    """Get detailed product information by SKU.

    Args:
        sku: Product SKU (e.g. 'MON-0051')
    """
    return await _call_remote("get_product", {"sku": sku})


@mcp.tool()
async def search_products(query: str) -> str:
    """Search products by name or description (case-insensitive, partial match).

    Args:
        query: Search query string
    """
    return await _call_remote("search_products", {"query": query})


@mcp.tool()
async def get_customer(customer_id: str) -> str:
    """Get customer information by UUID.

    Args:
        customer_id: Customer UUID (from verify_customer_pin)
    """
    return await _call_remote("get_customer", {"customer_id": customer_id})


@mcp.tool()
async def verify_customer_pin(email: str, pin: str) -> str:
    """Verify customer identity with email and 4-digit PIN.

    Args:
        email: Customer email address
        pin: 4-digit PIN (as string)
    """
    return await _call_remote("verify_customer_pin", {"email": email, "pin": pin})


@mcp.tool()
async def list_orders(
    customer_id: str | None = None,
    status: str | None = None,
) -> str:
    """List orders with optional filters by customer and status.

    Args:
        customer_id: Filter by customer UUID
        status: Filter by status — 'draft', 'submitted', 'approved', 'fulfilled', 'cancelled'
    """
    args = {}
    if customer_id is not None:
        args["customer_id"] = customer_id
    if status is not None:
        args["status"] = status
    return await _call_remote("list_orders", args)


@mcp.tool()
async def get_order(order_id: str) -> str:
    """Get detailed order information including items.

    Args:
        order_id: Order UUID (from list_orders)
    """
    return await _call_remote("get_order", {"order_id": order_id})


@mcp.tool()
async def create_order(customer_id: str, items: list[dict]) -> str:
    """Create a new order with items.

    Args:
        customer_id: Customer UUID (from verify_customer_pin)
        items: List of items, each with keys: sku (str), quantity (int), unit_price (str), currency (str)
    """
    return await _call_remote("create_order", {"customer_id": customer_id, "items": items})


def main():
    """Run the MCP proxy server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
