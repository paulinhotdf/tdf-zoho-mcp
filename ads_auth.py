"""
Ads OAuth2 Token Manager

Handles access tokens for the Google Ads API and the Meta Marketing API.

Google Ads uses an OAuth2 refresh token that must be exchanged for a
short-lived access token. Meta uses a long-lived system user token that is
sent as-is, so there is nothing to refresh.
"""

import os
import time
import logging
import httpx

logger = logging.getLogger("zoho-mcp.ads_auth")

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"


class GoogleAdsTokenManager:
    """Manages Google Ads OAuth2 access tokens with automatic refresh."""

    def __init__(self):
        self.client_id = os.environ.get("GOOGLE_ADS_CLIENT_ID", "")
        self.client_secret = os.environ.get("GOOGLE_ADS_CLIENT_SECRET", "")
        self.refresh_token = os.environ.get("GOOGLE_ADS_REFRESH_TOKEN", "")

        self._token: dict = {}

        if not self.client_id or not self.client_secret or not self.refresh_token:
            logger.warning(
                "Google Ads OAuth credentials not fully configured. "
                "Set GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET, "
                "GOOGLE_ADS_REFRESH_TOKEN."
            )

    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.refresh_token)

    async def get_token(self) -> str:
        """Get a valid access token, refreshing automatically if expired."""
        if self._token and self._token.get("expires_at", 0) > time.time() + 60:
            return self._token["access_token"]
        return await self._refresh()

    async def _refresh(self) -> str:
        logger.info("Refreshing Google Ads access token")
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    GOOGLE_TOKEN_URL,
                    data={
                        "grant_type": "refresh_token",
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "refresh_token": self.refresh_token,
                    },
                )
                data = resp.json()

            if "access_token" not in data:
                error_msg = data.get("error_description") or data.get(
                    "error", "Unknown error"
                )
                raise RuntimeError(f"Google Ads token refresh failed: {error_msg}")

            expires_in = data.get("expires_in", 3600)
            self._token = {
                "access_token": data["access_token"],
                "expires_at": time.time() + expires_in,
            }
            logger.info(f"Google Ads token refreshed, expires in {expires_in}s")
            return data["access_token"]

        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error refreshing Google token: {e.response.status_code}")
            raise RuntimeError(
                f"Failed to refresh Google Ads token: HTTP {e.response.status_code}"
            )
        except Exception as e:
            logger.error(f"Error refreshing Google Ads token: {e}")
            raise


class MetaTokenManager:
    """Holds the Meta Marketing API access token. Nothing to refresh."""

    def __init__(self):
        self.access_token = os.environ.get("META_ACCESS_TOKEN", "")

        if not self.access_token:
            logger.warning(
                "Meta access token not configured. Set META_ACCESS_TOKEN."
            )

    def is_configured(self) -> bool:
        return bool(self.access_token)

    def get_token(self) -> str:
        if not self.access_token:
            raise RuntimeError("META_ACCESS_TOKEN is not set.")
        return self.access_token


# Singletons
google_ads_tokens = GoogleAdsTokenManager()
meta_tokens = MetaTokenManager()
