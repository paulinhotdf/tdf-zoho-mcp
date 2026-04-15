"""
Zoho Analytics Tools

All MCP tools for interacting with Zoho Analytics API v2.

Note: Zoho Analytics API uses the org_id in the path for most endpoints.
The ZOHO_ANALYTICS_ORG_ID env var can be set, or it will be fetched automatically.
"""

import os
import json
import logging
from zoho_client import zoho_request

logger = logging.getLogger("zoho-mcp.analytics")

# Cache for org_id
_org_id_cache: str | None = None


async def _get_org_id() -> str:
    """Get the Zoho Analytics org ID, cached after first fetch."""
    global _org_id_cache

    # Check env var first
    env_org = os.environ.get("ZOHO_ANALYTICS_ORG_ID", "")
    if env_org:
        return env_org

    if _org_id_cache:
        return _org_id_cache

    # Fetch from API
    result = await zoho_request("analytics", "GET", "/orgs")
    if isinstance(result, dict) and "data" in result:
        orgs = result["data"].get("orgs", [])
        if orgs:
            _org_id_cache = str(orgs[0].get("orgId", ""))
            return _org_id_cache

    raise RuntimeError("Could not determine Zoho Analytics org ID. Set ZOHO_ANALYTICS_ORG_ID env var.")


def register_analytics_tools(mcp):
    """Register all Zoho Analytics tools on the MCP server."""

    @mcp.tool()
    async def zoho_analytics_get_workspaces() -> str:
        """
        List all workspaces in Zoho Analytics.
        Returns workspace IDs, names, and metadata.
        """
        org_id = await _get_org_id()
        result = await zoho_request(
            "analytics", "GET", f"/orgs/{org_id}/workspaces"
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_analytics_get_views(
        workspace_id: str,
    ) -> str:
        """
        List all views (tables, reports, dashboards) in a Zoho Analytics workspace.

        Args:
            workspace_id: The workspace ID
        """
        org_id = await _get_org_id()
        result = await zoho_request(
            "analytics", "GET", f"/orgs/{org_id}/workspaces/{workspace_id}/views"
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_analytics_get_view_data(
        workspace_id: str,
        view_id: str,
        criteria: str = "",
        limit: int = 100,
    ) -> str:
        """
        Get data from a Zoho Analytics view (table or report).

        Args:
            workspace_id: The workspace ID
            view_id: The view ID
            criteria: Filter criteria in Zoho Analytics format (e.g., '"Column" = \'value\'')
            limit: Maximum rows to return (max 5000)
        """
        org_id = await _get_org_id()
        body = {
            "config": {
                "responseFormat": "json",
                "limit": min(limit, 5000),
            }
        }
        if criteria:
            body["config"]["criteria"] = criteria

        result = await zoho_request(
            "analytics",
            "GET",
            f"/orgs/{org_id}/workspaces/{workspace_id}/views/{view_id}/data",
            params={"CONFIG": json.dumps(body["config"])},
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_analytics_run_sql(
        workspace_id: str,
        sql_query: str,
    ) -> str:
        """
        Run a SQL query against a Zoho Analytics workspace.

        Args:
            workspace_id: The workspace ID
            sql_query: SQL SELECT query to execute.
                       Use table/view names as they appear in Zoho Analytics.
                       Example: "SELECT * FROM \"Sales Data\" WHERE \"Region\" = 'South' LIMIT 100"
        """
        org_id = await _get_org_id()

        config = {
            "responseFormat": "json",
            "sqlQuery": sql_query,
        }

        result = await zoho_request(
            "analytics",
            "GET",
            f"/orgs/{org_id}/workspaces/{workspace_id}/data",
            params={"CONFIG": json.dumps(config)},
        )
        return json.dumps(result, ensure_ascii=False, default=str)
