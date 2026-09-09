"""
Meta Ads Tools

MCP tools for reading spend from the Meta Marketing API (Graph insights).

Mirrors the Google Ads module: the headline tool is meta_ads_spend_by_term,
which counts a campaign in full when its name matches, and otherwise looks at
ad set names inside campaigns whose names do not match. A campaign matched by
name is never re-counted at ad set level.
"""

import os
import re
import json
import logging

from ads_client import meta_get, clean_account_id, matches

logger = logging.getLogger("zoho-mcp.meta_ads")

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _valid_dates(start: str, end: str) -> str | None:
    if not DATE_RE.match(start or "") or not DATE_RE.match(end or ""):
        return "Datas devem estar no formato YYYY-MM-DD (ex: 2026-08-01)."
    if start > end:
        return f"Data inicial ({start}) e posterior a data final ({end})."
    return None


def _account(account_id: str) -> str:
    return clean_account_id(account_id or os.environ.get("META_AD_ACCOUNT_ID", ""))


def _spend(row: dict) -> float:
    try:
        return float(row.get("spend", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _num(row: dict, key: str) -> int:
    try:
        return int(float(row.get(key, 0) or 0))
    except (TypeError, ValueError):
        return 0


async def _insights(account: str, level: str, start: str, end: str) -> dict:
    """Fetch account insights at the given level for a date range."""
    fields = ["campaign_id", "campaign_name", "spend", "impressions", "clicks"]
    if level == "adset":
        fields[2:2] = ["adset_id", "adset_name"]

    params = {
        "level": level,
        "fields": ",".join(fields),
        "time_range": json.dumps({"since": start, "until": end}),
        "time_increment": "all_days",
        "limit": 500,
    }
    return await meta_get(f"{account}/insights", params)


def register_meta_ads_tools(mcp):
    """Register all Meta Ads tools on the MCP server."""

    @mcp.tool()
    async def meta_ads_list_accounts() -> str:
        """
        List the Meta ad accounts reachable with the configured access token.
        Use this to discover the account ID to query.
        """
        result = await meta_get(
            "me/adaccounts",
            {"fields": "id,name,account_status,currency", "limit": 200},
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def meta_ads_spend_by_campaign(
        start_date: str,
        end_date: str,
        account_id: str = "",
    ) -> str:
        """
        Total Meta Ads spend per campaign over a date range.

        Args:
            start_date: First day, inclusive (YYYY-MM-DD)
            end_date: Last day, inclusive (YYYY-MM-DD)
            account_id: Meta ad account ID. Defaults to META_AD_ACCOUNT_ID.
        """
        err = _valid_dates(start_date, end_date)
        if err:
            return json.dumps({"error": True, "message": err}, ensure_ascii=False)

        account = _account(account_id)
        if not account:
            return json.dumps(
                {"error": True, "message": "Informe account_id ou defina META_AD_ACCOUNT_ID."},
                ensure_ascii=False,
            )

        result = await _insights(account, "campaign", start_date, end_date)
        if result.get("error"):
            return json.dumps(result, ensure_ascii=False, default=str)

        campaigns = []
        total = 0.0
        for row in result["rows"]:
            spend = _spend(row)
            total += spend
            campaigns.append({
                "campaign_id": row.get("campaign_id"),
                "campaign_name": row.get("campaign_name"),
                "spend": round(spend, 2),
                "impressions": _num(row, "impressions"),
                "clicks": _num(row, "clicks"),
            })

        campaigns.sort(key=lambda c: c["spend"], reverse=True)
        return json.dumps({
            "period": {"start": start_date, "end": end_date},
            "account_id": account,
            "total_spend": round(total, 2),
            "campaigns": campaigns,
        }, ensure_ascii=False, default=str)

    @mcp.tool()
    async def meta_ads_spend_by_adset(
        start_date: str,
        end_date: str,
        account_id: str = "",
    ) -> str:
        """
        Total Meta Ads spend per ad set over a date range, with the parent
        campaign name on each row.

        Args:
            start_date: First day, inclusive (YYYY-MM-DD)
            end_date: Last day, inclusive (YYYY-MM-DD)
            account_id: Meta ad account ID. Defaults to META_AD_ACCOUNT_ID.
        """
        err = _valid_dates(start_date, end_date)
        if err:
            return json.dumps({"error": True, "message": err}, ensure_ascii=False)

        account = _account(account_id)
        if not account:
            return json.dumps(
                {"error": True, "message": "Informe account_id ou defina META_AD_ACCOUNT_ID."},
                ensure_ascii=False,
            )

        result = await _insights(account, "adset", start_date, end_date)
        if result.get("error"):
            return json.dumps(result, ensure_ascii=False, default=str)

        adsets = []
        total = 0.0
        for row in result["rows"]:
            spend = _spend(row)
            total += spend
            adsets.append({
                "campaign_id": row.get("campaign_id"),
                "campaign_name": row.get("campaign_name"),
                "adset_id": row.get("adset_id"),
                "adset_name": row.get("adset_name"),
                "spend": round(spend, 2),
                "impressions": _num(row, "impressions"),
                "clicks": _num(row, "clicks"),
            })

        adsets.sort(key=lambda a: a["spend"], reverse=True)
        return json.dumps({
            "period": {"start": start_date, "end": end_date},
            "account_id": account,
            "total_spend": round(total, 2),
            "adsets": adsets,
        }, ensure_ascii=False, default=str)

    @mcp.tool()
    async def meta_ads_spend_by_term(
        start_date: str,
        end_date: str,
        terms: str = "bebedouro",
        match_mode: str = "any",
        account_id: str = "",
    ) -> str:
        """
        Meta Ads spend attributable to a product term over a date range.

        Matches campaign names first; for campaigns that do NOT match by name,
        matches ad set names inside them. A campaign matched by name counts in
        full and is never re-counted at ad set level, so no double counting.

        Args:
            start_date: First day, inclusive (YYYY-MM-DD)
            end_date: Last day, inclusive (YYYY-MM-DD)
            terms: Comma-separated terms to match, accent and case insensitive
            match_mode: "any" (default) counts anything matching at least one
                   term. "all" requires every term, and at ad set level tests
                   the campaign name and ad set name together.
            account_id: Meta ad account ID. Defaults to META_AD_ACCOUNT_ID.
        """
        err = _valid_dates(start_date, end_date)
        if err:
            return json.dumps({"error": True, "message": err}, ensure_ascii=False)

        term_list = [t.strip() for t in (terms or "").split(",") if t.strip()]
        if not term_list:
            return json.dumps(
                {"error": True, "message": "Informe ao menos um termo de busca."},
                ensure_ascii=False,
            )

        match_mode = (match_mode or "any").lower().strip()
        if match_mode not in ("any", "all"):
            return json.dumps(
                {"error": True, "message": "match_mode deve ser 'any' ou 'all'."},
                ensure_ascii=False,
            )

        account = _account(account_id)
        if not account:
            return json.dumps(
                {"error": True, "message": "Informe account_id ou defina META_AD_ACCOUNT_ID."},
                ensure_ascii=False,
            )

        camp_result = await _insights(account, "campaign", start_date, end_date)
        if camp_result.get("error"):
            return json.dumps(camp_result, ensure_ascii=False, default=str)

        adset_result = await _insights(account, "adset", start_date, end_date)

        warnings: list[str] = []
        if adset_result.get("error"):
            warnings.append(
                "Nao foi possivel ler conjuntos de anuncios; o total considera "
                "apenas campanhas cujo nome casou com o termo."
            )

        matched_campaigns = []
        matched_campaign_ids: set[str] = set()
        account_total = 0.0

        for row in camp_result["rows"]:
            cid = str(row.get("campaign_id"))
            name = row.get("campaign_name") or ""
            spend = _spend(row)
            account_total += spend
            if matches(name, term_list, match_mode):
                matched_campaign_ids.add(cid)
                matched_campaigns.append({
                    "campaign_id": cid,
                    "campaign_name": name,
                    "spend": round(spend, 2),
                    "impressions": _num(row, "impressions"),
                    "clicks": _num(row, "clicks"),
                    "matched_on": "nome da campanha",
                })

        matched_adsets = []
        for row in (adset_result.get("rows") or []):
            cid = str(row.get("campaign_id"))
            if cid in matched_campaign_ids:
                continue
            name = row.get("adset_name") or ""
            scope = (
                f"{row.get('campaign_name') or ''} {name}"
                if match_mode == "all"
                else name
            )
            if not matches(scope, term_list, match_mode):
                continue
            matched_adsets.append({
                "campaign_id": cid,
                "campaign_name": row.get("campaign_name"),
                "adset_id": row.get("adset_id"),
                "adset_name": name,
                "spend": round(_spend(row), 2),
                "impressions": _num(row, "impressions"),
                "clicks": _num(row, "clicks"),
                "matched_on": "nome do conjunto de anuncios",
            })

        campaign_total = sum(c["spend"] for c in matched_campaigns)
        adset_total = sum(a["spend"] for a in matched_adsets)
        matched_campaigns.sort(key=lambda c: c["spend"], reverse=True)
        matched_adsets.sort(key=lambda a: a["spend"], reverse=True)

        return json.dumps({
            "period": {"start": start_date, "end": end_date},
            "terms": term_list,
            "match_mode": match_mode,
            "account_id": account,
            "total_spend": round(campaign_total + adset_total, 2),
            "breakdown": {
                "from_matched_campaigns": round(campaign_total, 2),
                "from_matched_adsets_in_other_campaigns": round(adset_total, 2),
            },
            "account_total_spend": round(account_total, 2),
            "matched_campaigns": matched_campaigns,
            "matched_adsets": matched_adsets,
            "warnings": warnings,
        }, ensure_ascii=False, default=str)
