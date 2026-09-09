"""
Google Ads Tools

MCP tools for reading spend from the Google Ads API using GAQL.

The headline tool is google_ads_spend_by_term, which answers questions like
"how much did we spend on bebedouro in August". It matches on three levels,
because spend for a product often lives in an ad group or asset group inside
a campaign whose name says nothing about that product:

  1. campaign name matches      -> the whole campaign counts
  2. otherwise, ad group name   -> only those ad groups count
  3. otherwise, asset group name (Performance Max) -> only those count

A campaign matched by name is never re-counted at group level, so totals do
not double count.
"""

import os
import re
import json
import logging

from ads_client import google_ads_search, google_ads_list_accounts, matches

logger = logging.getLogger("zoho-mcp.google_ads")

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _valid_dates(start: str, end: str) -> str | None:
    """Return an error message if the dates are malformed, else None."""
    if not DATE_RE.match(start or "") or not DATE_RE.match(end or ""):
        return "Datas devem estar no formato YYYY-MM-DD (ex: 2026-08-01)."
    if start > end:
        return f"Data inicial ({start}) e posterior a data final ({end})."
    return None


def _cost(row: dict) -> float:
    """Google Ads reports cost in micros; convert to currency units."""
    micros = (row.get("metrics") or {}).get("costMicros", 0)
    try:
        return int(micros) / 1_000_000
    except (TypeError, ValueError):
        return 0.0


def _metric_int(row: dict, key: str) -> int:
    try:
        return int((row.get("metrics") or {}).get(key, 0) or 0)
    except (TypeError, ValueError):
        return 0


def _metric_float(row: dict, key: str) -> float:
    try:
        return float((row.get("metrics") or {}).get(key, 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def register_google_ads_tools(mcp):
    """Register all Google Ads tools on the MCP server."""

    @mcp.tool()
    async def google_ads_list_accessible_accounts() -> str:
        """
        List the Google Ads customer IDs reachable with the configured
        credentials. Use this to discover the account ID to query.
        """
        result = await google_ads_list_accounts()
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def google_ads_spend_by_campaign(
        start_date: str,
        end_date: str,
        customer_id: str = "",
    ) -> str:
        """
        Total Google Ads spend per campaign over a date range.

        Args:
            start_date: First day, inclusive (YYYY-MM-DD)
            end_date: Last day, inclusive (YYYY-MM-DD)
            customer_id: Google Ads account ID. Defaults to GOOGLE_ADS_CUSTOMER_ID.
        """
        err = _valid_dates(start_date, end_date)
        if err:
            return json.dumps({"error": True, "message": err}, ensure_ascii=False)

        query = f"""
            SELECT campaign.id, campaign.name, campaign.status,
                   campaign.advertising_channel_type,
                   customer.currency_code,
                   metrics.cost_micros, metrics.impressions,
                   metrics.clicks, metrics.conversions
            FROM campaign
            WHERE segments.date BETWEEN '{start_date}' AND '{end_date}'
        """
        result = await google_ads_search(query, customer_id)
        if result.get("error"):
            return json.dumps(result, ensure_ascii=False, default=str)

        campaigns = []
        total = 0.0
        currency = ""
        for row in result["rows"]:
            camp = row.get("campaign") or {}
            currency = currency or (row.get("customer") or {}).get("currencyCode", "")
            cost = _cost(row)
            total += cost
            campaigns.append({
                "campaign_id": camp.get("id"),
                "campaign_name": camp.get("name"),
                "channel_type": camp.get("advertisingChannelType"),
                "status": camp.get("status"),
                "cost": round(cost, 2),
                "impressions": _metric_int(row, "impressions"),
                "clicks": _metric_int(row, "clicks"),
                "conversions": round(_metric_float(row, "conversions"), 2),
            })

        campaigns.sort(key=lambda c: c["cost"], reverse=True)
        return json.dumps({
            "period": {"start": start_date, "end": end_date},
            "customer_id": result.get("customer_id"),
            "currency": currency,
            "total_cost": round(total, 2),
            "campaigns": campaigns,
        }, ensure_ascii=False, default=str)

    @mcp.tool()
    async def google_ads_spend_by_ad_group(
        start_date: str,
        end_date: str,
        customer_id: str = "",
    ) -> str:
        """
        Total Google Ads spend per ad group over a date range, with the parent
        campaign name on each row. Use this to find spend for a product that
        lives inside a campaign whose name does not mention it.

        Note: Performance Max campaigns have asset groups, not ad groups, and
        do not appear here. Use google_ads_spend_by_asset_group for those.

        Args:
            start_date: First day, inclusive (YYYY-MM-DD)
            end_date: Last day, inclusive (YYYY-MM-DD)
            customer_id: Google Ads account ID. Defaults to GOOGLE_ADS_CUSTOMER_ID.
        """
        err = _valid_dates(start_date, end_date)
        if err:
            return json.dumps({"error": True, "message": err}, ensure_ascii=False)

        query = f"""
            SELECT campaign.id, campaign.name,
                   ad_group.id, ad_group.name, ad_group.status,
                   customer.currency_code,
                   metrics.cost_micros, metrics.impressions,
                   metrics.clicks, metrics.conversions
            FROM ad_group
            WHERE segments.date BETWEEN '{start_date}' AND '{end_date}'
        """
        result = await google_ads_search(query, customer_id)
        if result.get("error"):
            return json.dumps(result, ensure_ascii=False, default=str)

        groups = []
        total = 0.0
        currency = ""
        for row in result["rows"]:
            camp = row.get("campaign") or {}
            grp = row.get("adGroup") or {}
            currency = currency or (row.get("customer") or {}).get("currencyCode", "")
            cost = _cost(row)
            total += cost
            groups.append({
                "campaign_id": camp.get("id"),
                "campaign_name": camp.get("name"),
                "ad_group_id": grp.get("id"),
                "ad_group_name": grp.get("name"),
                "status": grp.get("status"),
                "cost": round(cost, 2),
                "impressions": _metric_int(row, "impressions"),
                "clicks": _metric_int(row, "clicks"),
                "conversions": round(_metric_float(row, "conversions"), 2),
            })

        groups.sort(key=lambda g: g["cost"], reverse=True)
        return json.dumps({
            "period": {"start": start_date, "end": end_date},
            "customer_id": result.get("customer_id"),
            "currency": currency,
            "total_cost": round(total, 2),
            "ad_groups": groups,
        }, ensure_ascii=False, default=str)

    @mcp.tool()
    async def google_ads_spend_by_asset_group(
        start_date: str,
        end_date: str,
        customer_id: str = "",
    ) -> str:
        """
        Total Google Ads spend per asset group (Performance Max) over a date
        range, with the parent campaign name on each row.

        Args:
            start_date: First day, inclusive (YYYY-MM-DD)
            end_date: Last day, inclusive (YYYY-MM-DD)
            customer_id: Google Ads account ID. Defaults to GOOGLE_ADS_CUSTOMER_ID.
        """
        err = _valid_dates(start_date, end_date)
        if err:
            return json.dumps({"error": True, "message": err}, ensure_ascii=False)

        query = f"""
            SELECT campaign.id, campaign.name,
                   asset_group.id, asset_group.name, asset_group.status,
                   metrics.cost_micros, metrics.impressions,
                   metrics.clicks, metrics.conversions
            FROM asset_group
            WHERE segments.date BETWEEN '{start_date}' AND '{end_date}'
        """
        result = await google_ads_search(query, customer_id)
        if result.get("error"):
            return json.dumps(result, ensure_ascii=False, default=str)

        groups = []
        total = 0.0
        for row in result["rows"]:
            camp = row.get("campaign") or {}
            grp = row.get("assetGroup") or {}
            cost = _cost(row)
            total += cost
            groups.append({
                "campaign_id": camp.get("id"),
                "campaign_name": camp.get("name"),
                "asset_group_id": grp.get("id"),
                "asset_group_name": grp.get("name"),
                "status": grp.get("status"),
                "cost": round(cost, 2),
                "impressions": _metric_int(row, "impressions"),
                "clicks": _metric_int(row, "clicks"),
                "conversions": round(_metric_float(row, "conversions"), 2),
            })

        groups.sort(key=lambda g: g["cost"], reverse=True)
        return json.dumps({
            "period": {"start": start_date, "end": end_date},
            "customer_id": result.get("customer_id"),
            "total_cost": round(total, 2),
            "asset_groups": groups,
        }, ensure_ascii=False, default=str)

    @mcp.tool()
    async def google_ads_spend_by_term(
        start_date: str,
        end_date: str,
        terms: str = "bebedouro",
        match_mode: str = "any",
        customer_id: str = "",
    ) -> str:
        """
        Google Ads spend attributable to a product term over a date range.

        Matches campaign names first; for campaigns that do NOT match by name,
        matches ad group and asset group names inside them. A campaign matched
        by name counts in full and is never re-counted at group level, so the
        total never double counts.

        Args:
            start_date: First day, inclusive (YYYY-MM-DD)
            end_date: Last day, inclusive (YYYY-MM-DD)
            terms: Comma-separated terms to match, accent and case insensitive
                   (e.g. "bebedouro,purificador")
            match_mode: "any" (default) counts anything matching at least one
                   term. "all" requires every term, and at group level tests
                   the campaign name and group name together — so "bebedouro,
                   mococa" matches an ad group named "Bebedouro" inside a
                   campaign named "Mococa", without dragging in every other
                   Mococa campaign.
            customer_id: Google Ads account ID. Defaults to GOOGLE_ADS_CUSTOMER_ID.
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

        campaign_q = f"""
            SELECT campaign.id, campaign.name,
                   campaign.advertising_channel_type,
                   customer.currency_code,
                   metrics.cost_micros, metrics.impressions,
                   metrics.clicks, metrics.conversions
            FROM campaign
            WHERE segments.date BETWEEN '{start_date}' AND '{end_date}'
        """
        camp_result = await google_ads_search(campaign_q, customer_id)
        if camp_result.get("error"):
            return json.dumps(camp_result, ensure_ascii=False, default=str)

        ad_group_q = f"""
            SELECT campaign.id, campaign.name, ad_group.id, ad_group.name,
                   metrics.cost_micros, metrics.impressions,
                   metrics.clicks, metrics.conversions
            FROM ad_group
            WHERE segments.date BETWEEN '{start_date}' AND '{end_date}'
        """
        ag_result = await google_ads_search(ad_group_q, customer_id)

        asset_group_q = f"""
            SELECT campaign.id, campaign.name, asset_group.id, asset_group.name,
                   metrics.cost_micros, metrics.impressions,
                   metrics.clicks, metrics.conversions
            FROM asset_group
            WHERE segments.date BETWEEN '{start_date}' AND '{end_date}'
        """
        asg_result = await google_ads_search(asset_group_q, customer_id)

        warnings: list[str] = []
        if ag_result.get("error"):
            warnings.append(
                "Nao foi possivel ler grupos de anuncios; o total considera "
                "apenas campanhas cujo nome casou com o termo."
            )
        if asg_result.get("error"):
            warnings.append(
                "Nao foi possivel ler asset groups (Performance Max); verba de "
                "PMax pode estar subestimada."
            )

        # Campaign-level pass.
        currency = ""
        matched_campaigns = []
        campaign_cost: dict[str, float] = {}
        campaign_channel: dict[str, str] = {}
        campaign_names: dict[str, str] = {}
        matched_campaign_ids: set[str] = set()

        for row in camp_result["rows"]:
            camp = row.get("campaign") or {}
            cid = str(camp.get("id"))
            name = camp.get("name") or ""
            currency = currency or (row.get("customer") or {}).get("currencyCode", "")
            cost = _cost(row)
            campaign_cost[cid] = cost
            campaign_names[cid] = name
            campaign_channel[cid] = camp.get("advertisingChannelType") or ""

            if matches(name, term_list, match_mode):
                matched_campaign_ids.add(cid)
                matched_campaigns.append({
                    "campaign_id": cid,
                    "campaign_name": name,
                    "channel_type": campaign_channel[cid],
                    "cost": round(cost, 2),
                    "impressions": _metric_int(row, "impressions"),
                    "clicks": _metric_int(row, "clicks"),
                    "conversions": round(_metric_float(row, "conversions"), 2),
                    "matched_on": "nome da campanha",
                })

        # Group-level pass, only inside campaigns that did NOT match by name.
        matched_groups = []
        campaigns_with_ad_groups: set[str] = set()

        for row in (ag_result.get("rows") or []):
            camp = row.get("campaign") or {}
            grp = row.get("adGroup") or {}
            cid = str(camp.get("id"))
            campaigns_with_ad_groups.add(cid)
            if cid in matched_campaign_ids:
                continue
            name = grp.get("name") or ""
            scope = f"{camp.get('name') or ''} {name}" if match_mode == "all" else name
            if not matches(scope, term_list, match_mode):
                continue
            matched_groups.append({
                "campaign_id": cid,
                "campaign_name": camp.get("name"),
                "group_id": grp.get("id"),
                "group_name": name,
                "group_type": "ad_group",
                "cost": round(_cost(row), 2),
                "impressions": _metric_int(row, "impressions"),
                "clicks": _metric_int(row, "clicks"),
                "conversions": round(_metric_float(row, "conversions"), 2),
                "matched_on": "nome do grupo de anuncios",
            })

        campaigns_with_asset_groups: set[str] = set()
        for row in (asg_result.get("rows") or []):
            camp = row.get("campaign") or {}
            grp = row.get("assetGroup") or {}
            cid = str(camp.get("id"))
            campaigns_with_asset_groups.add(cid)
            if cid in matched_campaign_ids:
                continue
            name = grp.get("name") or ""
            scope = f"{camp.get('name') or ''} {name}" if match_mode == "all" else name
            if not matches(scope, term_list, match_mode):
                continue
            matched_groups.append({
                "campaign_id": cid,
                "campaign_name": camp.get("name"),
                "group_id": grp.get("id"),
                "group_name": name,
                "group_type": "asset_group",
                "cost": round(_cost(row), 2),
                "impressions": _metric_int(row, "impressions"),
                "clicks": _metric_int(row, "clicks"),
                "conversions": round(_metric_float(row, "conversions"), 2),
                "matched_on": "nome do asset group (PMax)",
            })

        # Flag campaigns we could not inspect below campaign level.
        blind_spots = []
        for cid, cost in campaign_cost.items():
            if cid in matched_campaign_ids or cost <= 0:
                continue
            if cid in campaigns_with_ad_groups or cid in campaigns_with_asset_groups:
                continue
            blind_spots.append({
                "campaign_id": cid,
                "campaign_name": campaign_names.get(cid),
                "channel_type": campaign_channel.get(cid),
                "cost": round(cost, 2),
            })

        if blind_spots:
            warnings.append(
                f"{len(blind_spots)} campanha(s) com verba no periodo nao expuseram "
                "grupos para inspecao. Se alguma delas anuncia o produto, a verba "
                "dela nao esta no total. Veja 'uninspected_campaigns'."
            )

        campaign_total = sum(c["cost"] for c in matched_campaigns)
        group_total = sum(g["cost"] for g in matched_groups)
        matched_campaigns.sort(key=lambda c: c["cost"], reverse=True)
        matched_groups.sort(key=lambda g: g["cost"], reverse=True)

        return json.dumps({
            "period": {"start": start_date, "end": end_date},
            "terms": term_list,
            "match_mode": match_mode,
            "customer_id": camp_result.get("customer_id"),
            "currency": currency,
            "total_cost": round(campaign_total + group_total, 2),
            "breakdown": {
                "from_matched_campaigns": round(campaign_total, 2),
                "from_matched_groups_in_other_campaigns": round(group_total, 2),
            },
            "account_total_cost": round(sum(campaign_cost.values()), 2),
            "matched_campaigns": matched_campaigns,
            "matched_groups": matched_groups,
            "uninspected_campaigns": blind_spots,
            "warnings": warnings,
        }, ensure_ascii=False, default=str)

    @mcp.tool()
    async def google_ads_run_gaql(
        query: str,
        customer_id: str = "",
    ) -> str:
        """
        Run an arbitrary GAQL query against the Google Ads API. Use when the
        purpose-built tools do not cover the cut you need.

        Args:
            query: A GAQL query string
            customer_id: Google Ads account ID. Defaults to GOOGLE_ADS_CUSTOMER_ID.
        """
        result = await google_ads_search(query, customer_id)
        return json.dumps(result, ensure_ascii=False, default=str)
