"""
Zoho MCP Server — Tudo de Filtro

Unified MCP server for Zoho CRM, Zoho Cliq, and Zoho Analytics.
Deployed on Railway with Streamable HTTP transport.

Environment variables required:
    ZOHO_CLIENT_ID          — Zoho OAuth2 client ID
    ZOHO_CLIENT_SECRET      — Zoho OAuth2 client secret
    ZOHO_REFRESH_TOKEN      — Zoho OAuth2 refresh token (CRM + Analytics scopes)
    ZOHO_CLIQ_REFRESH_TOKEN — Zoho OAuth2 refresh token for Cliq (optional, defaults to ZOHO_REFRESH_TOKEN)
    ZOHO_ANALYTICS_ORG_ID   — Zoho Analytics org ID (optional, auto-detected)
    PORT                    — Server port (Railway provides this)
"""

import os
import logging

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.routing import Mount, Route
from starlette.responses import JSONResponse

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("zoho-mcp")

# ── MCP Server ──────────────────────────────────────────────────────────────

mcp = FastMCP(
    "zoho-mcp",
    instructions=(
        "Zoho MCP Server for Tudo de Filtro. "
        "Provides tools for Zoho CRM (search, create, update records), "
        "Zoho Cliq (send messages, list channels), "
        "and Zoho Analytics (query workspaces, views, run SQL). "
        "All modules use the US datacenter (zohoapis.com)."
    ),
)

# ── Register all tools ──────────────────────────────────────────────────────

from tools_crm import register_crm_tools
from tools_cliq import register_cliq_tools
from tools_analytics import register_analytics_tools

register_crm_tools(mcp)
register_cliq_tools(mcp)
register_analytics_tools(mcp)

logger.info("All Zoho MCP tools registered")

# ── Health endpoint ─────────────────────────────────────────────────────────


async def health(request):
    return JSONResponse({
        "status": "ok",
        "server": "zoho-mcp",
        "version": "1.0.0",
        "services": ["crm", "cliq", "analytics"],
    })


# ── Starlette app with MCP mounted ─────────────────────────────────────────

app = Starlette(
    routes=[
        Route("/health", health),
        Route("/", health),
        Mount("/mcp", app=mcp.streamable_http_app()),
    ],
)

# ── Run ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    logger.info(f"Starting Zoho MCP server on 0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
