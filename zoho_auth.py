"""
Zoho OAuth2 Token Manager

Handles automatic token refresh for Zoho APIs.
Supports separate tokens for CRM/Analytics and Cliq if needed.
"""

import os
import time
import logging
import httpx

logger = logging.getLogger("zoho-mcp.auth")

ZOHO_TOKEN_URL = "https://accounts.zoho.com/oauth/v2/token"


class ZohoTokenManager:
    """Manages Zoho OAuth2 access tokens with automatic refresh."""

    def __init__(self):
        self.client_id = os.environ.get("ZOHO_CLIENT_ID", "")
        self.client_secret = os.environ.get("ZOHO_CLIENT_SECRET", "")
        self.refresh_token = os.environ.get("ZOHO_REFRESH_TOKEN", "")
        # Cliq may use a separate refresh token with different scopes
        self.cliq_refresh_token = os.environ.get(
            "ZOHO_CLIQ_REFRESH_TOKEN", self.refresh_token
        )

        # Token cache: { "crm": {"access_token": ..., "expires_at": ...}, "cliq": {...} }
        self._tokens: dict[str, dict] = {}

        if not self.client_id or not self.client_secret or not self.refresh_token:
            logger.warning(
                "Zoho OAuth credentials not fully configured. "
                "Set ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET, ZOHO_REFRESH_TOKEN."
            )

    async def get_token(self, service: str = "crm") -> str:
        """
        Get a valid access token for the given service.
        Refreshes automatically if expired or missing.

        service: 'crm' (also used for Analytics) or 'cliq'
        """
        cached = self._tokens.get(service)
        if cached and cached.get("expires_at", 0) > time.time() + 60:
            return cached["access_token"]

        # Need to refresh
        refresh_tok = (
            self.cliq_refresh_token if service == "cliq" else self.refresh_token
        )
        return await self._refresh(service, refresh_tok)

    async def _refresh(self, service: str, refresh_token: str) -> str:
        """Refresh the access token using the refresh token."""
        logger.info(f"Refreshing Zoho access token for service: {service}")
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    ZOHO_TOKEN_URL,
                    data={
                        "grant_type": "refresh_token",
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "refresh_token": refresh_token,
                    },
                )
                resp.raise_for_status()
                data = resp.json()

            if "access_token" not in data:
                error_msg = data.get("error", "Unknown error")
                raise RuntimeError(f"Token refresh failed: {error_msg}")

            expires_in = data.get("expires_in", 3600)
            self._tokens[service] = {
                "access_token": data["access_token"],
                "expires_at": time.time() + expires_in,
            }
            logger.info(
                f"Token refreshed for {service}, expires in {expires_in}s"
            )
            return data["access_token"]

        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error refreshing token: {e.response.status_code}")
            raise RuntimeError(
                f"Failed to refresh Zoho token: HTTP {e.response.status_code}"
            )
        except Exception as e:
            logger.error(f"Error refreshing token: {e}")
            raise


# Singleton
token_manager = ZohoTokenManager()
