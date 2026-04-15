"""
Zoho API HTTP Client

Centralized HTTP client with automatic auth header injection.
"""

import logging
import httpx
from zoho_auth import token_manager

logger = logging.getLogger("zoho-mcp.client")

# Base URLs for Zoho services (US datacenter)
BASE_URLS = {
    "crm": "https://www.zohoapis.com/crm/v5",
    "cliq": "https://cliq.zoho.com/api/v2",
    "analytics": "https://analyticsapi.zoho.com/api/v2",
}


async def zoho_request(
    service: str,
    method: str,
    path: str,
    params: dict | None = None,
    json_body: dict | None = None,
    extra_headers: dict | None = None,
) -> dict:
    """
    Make an authenticated request to a Zoho API.

    service: 'crm', 'cliq', or 'analytics'
    method: 'GET', 'POST', 'PUT', 'PATCH', 'DELETE'
    path: API path (e.g., '/Leads' for CRM, '/channels' for Cliq)
    params: Query parameters
    json_body: JSON body for POST/PUT/PATCH
    extra_headers: Additional headers
    """
    token_service = "cliq" if service == "cliq" else "crm"
    access_token = await token_manager.get_token(token_service)

    base_url = BASE_URLS[service]
    url = f"{base_url}{path}"

    headers = {
        "Authorization": f"Zoho-oauthtoken {access_token}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    logger.debug(f"{method} {url} params={params}")

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.request(
                method=method,
                url=url,
                params=params,
                json=json_body,
                headers=headers,
            )

        # Try to parse JSON response
        try:
            data = resp.json()
        except Exception:
            data = {"raw_response": resp.text, "status_code": resp.status_code}

        # If unauthorized, try one token refresh and retry
        if resp.status_code == 401:
            logger.warning("Got 401, attempting token refresh and retry...")
            token_manager._tokens.pop(token_service, None)
            access_token = await token_manager.get_token(token_service)
            headers["Authorization"] = f"Zoho-oauthtoken {access_token}"

            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.request(
                    method=method,
                    url=url,
                    params=params,
                    json=json_body,
                    headers=headers,
                )
            try:
                data = resp.json()
            except Exception:
                data = {"raw_response": resp.text, "status_code": resp.status_code}

        if resp.status_code >= 400:
            logger.error(f"Zoho API error: {resp.status_code} - {data}")
            return {
                "error": True,
                "status_code": resp.status_code,
                "details": data,
            }

        return data

    except httpx.TimeoutException:
        return {"error": True, "message": "Request timed out after 30 seconds"}
    except Exception as e:
        logger.error(f"Request failed: {e}")
        return {"error": True, "message": str(e)}
