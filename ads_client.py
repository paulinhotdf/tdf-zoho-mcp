"""
Ads API HTTP Clients

Thin wrappers over the Google Ads API (GAQL via searchStream) and the
Meta Marketing API (Graph insights), with auth header injection and paging.
"""

import os
import re
import logging
import unicodedata
import httpx

from ads_auth import google_ads_tokens, meta_tokens

logger = logging.getLogger("zoho-mcp.ads_client")

# API versions are pinned via env so the server survives a Google/Meta
# version sunset without a code change.
GOOGLE_ADS_API_VERSION = os.environ.get("GOOGLE_ADS_API_VERSION", "v21")
META_API_VERSION = os.environ.get("META_API_VERSION", "v21.0")

GOOGLE_ADS_BASE = "https://googleads.googleapis.com"
META_BASE = "https://graph.facebook.com"


def normalize(text: str) -> str:
    """Lowercase and strip accents, so 'Bebedouros' matches 'bebedouro'."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = decomposed.encode("ascii", "ignore").decode("ascii")
    return stripped.lower().strip()


def matches_any(text: str, terms: list[str]) -> bool:
    """True if any term appears in text, ignoring case and accents."""
    haystack = normalize(text)
    return any(normalize(t) in haystack for t in terms if t)


def matches_all(text: str, terms: list[str]) -> bool:
    """True if every term appears in text, ignoring case and accents."""
    haystack = normalize(text)
    cleaned = [normalize(t) for t in terms if t]
    return bool(cleaned) and all(t in haystack for t in cleaned)


def matches(text: str, terms: list[str], mode: str = "any") -> bool:
    """Dispatch to matches_all or matches_any by mode."""
    return matches_all(text, terms) if mode == "all" else matches_any(text, terms)


def clean_customer_id(customer_id: str) -> str:
    """Google Ads customer IDs travel without dashes in the API path."""
    return re.sub(r"[^0-9]", "", customer_id or "")


def clean_account_id(account_id: str) -> str:
    """Meta ad account IDs must carry the 'act_' prefix exactly once."""
    raw = (account_id or "").strip()
    digits = re.sub(r"[^0-9]", "", raw)
    return f"act_{digits}" if digits else ""


# ── Google Ads ──────────────────────────────────────────────────────────────


async def google_ads_search(query: str, customer_id: str | None = None) -> dict:
    """
    Run a GAQL query against the Google Ads API via searchStream.

    Returns {"rows": [...]} on success, or {"error": True, ...} on failure.
    """
    if not google_ads_tokens.is_configured():
        return {
            "error": True,
            "message": (
                "Google Ads nao configurado. Defina GOOGLE_ADS_CLIENT_ID, "
                "GOOGLE_ADS_CLIENT_SECRET, GOOGLE_ADS_REFRESH_TOKEN e "
                "GOOGLE_ADS_DEVELOPER_TOKEN nas variaveis do Railway."
            ),
        }

    developer_token = os.environ.get("GOOGLE_ADS_DEVELOPER_TOKEN", "")
    if not developer_token:
        return {"error": True, "message": "GOOGLE_ADS_DEVELOPER_TOKEN nao definido."}

    cid = clean_customer_id(customer_id or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))
    if not cid:
        return {
            "error": True,
            "message": (
                "Nenhuma conta de anuncios informada. Passe customer_id ou "
                "defina GOOGLE_ADS_CUSTOMER_ID."
            ),
        }

    try:
        access_token = await google_ads_tokens.get_token()
    except Exception as e:
        return {"error": True, "message": str(e)}

    headers = {
        "Authorization": f"Bearer {access_token}",
        "developer-token": developer_token,
        "Content-Type": "application/json",
    }

    login_cid = clean_customer_id(os.environ.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID", ""))
    if login_cid:
        headers["login-customer-id"] = login_cid

    url = f"{GOOGLE_ADS_BASE}/{GOOGLE_ADS_API_VERSION}/customers/{cid}/googleAds:searchStream"

    try:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(url, headers=headers, json={"query": query})

        try:
            payload = resp.json()
        except Exception:
            return {
                "error": True,
                "status_code": resp.status_code,
                "message": resp.text[:1000],
            }

        if resp.status_code >= 400:
            logger.error(f"Google Ads API error {resp.status_code}: {payload}")
            return {
                "error": True,
                "status_code": resp.status_code,
                "details": payload,
                "hint": (
                    "Se o erro citar versao invalida, ajuste GOOGLE_ADS_API_VERSION. "
                    "Se citar permissao, confira o login-customer-id (MCC)."
                ),
            }

        # searchStream returns a list of batches: [{"results": [...]}, ...]
        rows: list[dict] = []
        batches = payload if isinstance(payload, list) else [payload]
        for batch in batches:
            rows.extend(batch.get("results", []) or [])

        return {"rows": rows, "customer_id": cid}

    except httpx.TimeoutException:
        return {"error": True, "message": "Google Ads: timeout apos 120s."}
    except Exception as e:
        logger.error(f"Google Ads request failed: {e}")
        return {"error": True, "message": str(e)}


async def google_ads_list_accounts() -> dict:
    """List the customer IDs the configured credentials can reach."""
    if not google_ads_tokens.is_configured():
        return {"error": True, "message": "Google Ads nao configurado."}

    developer_token = os.environ.get("GOOGLE_ADS_DEVELOPER_TOKEN", "")
    if not developer_token:
        return {"error": True, "message": "GOOGLE_ADS_DEVELOPER_TOKEN nao definido."}

    try:
        access_token = await google_ads_tokens.get_token()
    except Exception as e:
        return {"error": True, "message": str(e)}

    url = f"{GOOGLE_ADS_BASE}/{GOOGLE_ADS_API_VERSION}/customers:listAccessibleCustomers"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "developer-token": developer_token,
    }

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.get(url, headers=headers)
        payload = resp.json()
        if resp.status_code >= 400:
            return {"error": True, "status_code": resp.status_code, "details": payload}
        return payload
    except Exception as e:
        return {"error": True, "message": str(e)}


# ── Meta Marketing API ──────────────────────────────────────────────────────


async def meta_get(path: str, params: dict) -> dict:
    """
    GET a Meta Graph API edge, following paging until exhausted.

    Returns {"rows": [...]} on success, or {"error": True, ...} on failure.
    """
    if not meta_tokens.is_configured():
        return {
            "error": True,
            "message": (
                "Meta nao configurado. Defina META_ACCESS_TOKEN e "
                "META_AD_ACCOUNT_ID nas variaveis do Railway."
            ),
        }

    url = f"{META_BASE}/{META_API_VERSION}/{path.lstrip('/')}"
    query = dict(params)
    query["access_token"] = meta_tokens.get_token()

    rows: list[dict] = []
    pages = 0

    try:
        async with httpx.AsyncClient(timeout=120) as client:
            while url and pages < 50:
                resp = await client.get(url, params=query)
                payload = resp.json()

                if resp.status_code >= 400:
                    logger.error(f"Meta API error {resp.status_code}: {payload}")
                    return {
                        "error": True,
                        "status_code": resp.status_code,
                        "details": payload,
                    }

                rows.extend(payload.get("data", []) or [])
                pages += 1

                # The 'next' URL already carries token and cursor.
                url = (payload.get("paging") or {}).get("next")
                query = {}

        return {"rows": rows}

    except httpx.TimeoutException:
        return {"error": True, "message": "Meta: timeout apos 120s."}
    except Exception as e:
        logger.error(f"Meta request failed: {e}")
        return {"error": True, "message": str(e)}
