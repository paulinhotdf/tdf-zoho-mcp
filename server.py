"""
Zoho MCP Server — Tudo de Filtro

Unified MCP server for Zoho CRM, Zoho Cliq, Zoho Analytics, and paid media
(Google Ads and Meta Ads).
Deployed on Railway with Streamable HTTP transport.

Environment variables required:
    ZOHO_CLIENT_ID          — Zoho OAuth2 client ID
    ZOHO_CLIENT_SECRET      — Zoho OAuth2 client secret
    ZOHO_REFRESH_TOKEN      — Zoho OAuth2 refresh token (CRM + Analytics scopes)
    ZOHO_CLIQ_REFRESH_TOKEN — Zoho OAuth2 refresh token for Cliq (optional, defaults to ZOHO_REFRESH_TOKEN)
    ZOHO_ANALYTICS_ORG_ID   — Zoho Analytics org ID (optional, auto-detected)
    PORT                    — Server port (Railway provides this)

Paid media (optional — each block only registers if fully configured):
    GOOGLE_ADS_DEVELOPER_TOKEN   — Google Ads API developer token
    GOOGLE_ADS_CLIENT_ID         — Google OAuth2 client ID
    GOOGLE_ADS_CLIENT_SECRET     — Google OAuth2 client secret
    GOOGLE_ADS_REFRESH_TOKEN     — Google OAuth2 refresh token
    GOOGLE_ADS_CUSTOMER_ID       — Default ad account ID (digits only)
    GOOGLE_ADS_LOGIN_CUSTOMER_ID — MCC/manager account ID (optional)
    GOOGLE_ADS_API_VERSION       — Google Ads API version (default: v21)

    META_ACCESS_TOKEN            — Meta long-lived / system user token
    META_AD_ACCOUNT_ID           — Default ad account ID (act_XXXX or digits)
    META_API_VERSION             — Graph API version (default: v21.0)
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

SERVICES = ["crm", "cliq", "analytics"]

# Paid media registers only when its credentials are present, so a deploy
# without them keeps working exactly as before.
from ads_auth import google_ads_tokens, meta_tokens

if google_ads_tokens.is_configured() and os.environ.get("GOOGLE_ADS_DEVELOPER_TOKEN"):
    from tools_google_ads import register_google_ads_tools

    register_google_ads_tools(mcp)
    SERVICES.append("google_ads")
    logger.info("Google Ads tools registered")
else:
    logger.warning("Google Ads tools NOT registered — credentials incomplete")

if meta_tokens.is_configured():
    from tools_meta_ads import register_meta_ads_tools

    register_meta_ads_tools(mcp)
    SERVICES.append("meta_ads")
    logger.info("Meta Ads tools registered")
else:
    logger.warning("Meta Ads tools NOT registered — META_ACCESS_TOKEN missing")

logger.info(f"MCP tools registered for: {', '.join(SERVICES)}")

# ── Health endpoint ─────────────────────────────────────────────────────────


async def health(request):
    return JSONResponse({
        "status": "ok",
        "server": "zoho-mcp",
        "version": "1.1.0",
        "services": SERVICES,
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
    logger.info(f"Starting Zoho MCP server on 0.0.0.0:{port} — services: {SERVICES}")
    uvicorn.run(app, host="0.0.0.0", port=port)
