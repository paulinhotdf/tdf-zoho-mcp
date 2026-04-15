"""
Zoho CRM Tools

All MCP tools for interacting with Zoho CRM v5 API.
"""

import json
import logging
from zoho_client import zoho_request

logger = logging.getLogger("zoho-mcp.crm")


def register_crm_tools(mcp):
    """Register all Zoho CRM tools on the MCP server."""

    @mcp.tool()
    async def zoho_crm_search_records(
        module: str,
        criteria: str,
        fields: str = "",
        per_page: int = 20,
        page: int = 1,
    ) -> str:
        """
        Search records in any Zoho CRM module using criteria.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals, Accounts)
            criteria: Search criteria in Zoho format, e.g.:
                      '(Last_Name:equals:Smith)'
                      '((Email:equals:test@mail.com)and(Lead_Status:equals:Contacted))'
            fields: Comma-separated field API names to return (empty = all fields)
            per_page: Records per page (max 200)
            page: Page number
        """
        params = {
            "criteria": criteria,
            "per_page": min(per_page, 200),
            "page": page,
        }
        if fields:
            params["fields"] = fields

        result = await zoho_request("crm", "GET", f"/{module}/search", params=params)
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_get_record(
        module: str,
        record_id: str,
        fields: str = "",
    ) -> str:
        """
        Get a single record from Zoho CRM by its ID.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals)
            record_id: The record ID
            fields: Comma-separated field API names to return (empty = all fields)
        """
        params = {}
        if fields:
            params["fields"] = fields

        result = await zoho_request(
            "crm", "GET", f"/{module}/{record_id}", params=params or None
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_get_records(
        module: str,
        fields: str = "",
        sort_by: str = "",
        sort_order: str = "desc",
        per_page: int = 20,
        page: int = 1,
    ) -> str:
        """
        List records from a Zoho CRM module with optional sorting and pagination.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals, Accounts)
            fields: Comma-separated field API names to return (empty = all fields)
            sort_by: Field API name to sort by (e.g., Created_Time, Modified_Time)
            sort_order: 'asc' or 'desc'
            per_page: Records per page (max 200)
            page: Page number
        """
        params = {
            "per_page": min(per_page, 200),
            "page": page,
        }
        if fields:
            params["fields"] = fields
        if sort_by:
            params["sort_by"] = sort_by
            params["sort_order"] = sort_order

        result = await zoho_request("crm", "GET", f"/{module}", params=params)
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_create_record(
        module: str,
        data: str,
    ) -> str:
        """
        Create a new record in a Zoho CRM module.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals)
            data: JSON string with the record data, e.g.:
                  '{"Last_Name": "Silva", "Email": "test@mail.com", "Phone": "11999998888"}'
        """
        try:
            record_data = json.loads(data) if isinstance(data, str) else data
        except json.JSONDecodeError as e:
            return json.dumps({"error": True, "message": f"Invalid JSON data: {e}"})

        body = {"data": [record_data]}
        result = await zoho_request("crm", "POST", f"/{module}", json_body=body)
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_update_record(
        module: str,
        record_id: str,
        data: str,
    ) -> str:
        """
        Update an existing record in Zoho CRM.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals)
            record_id: The record ID to update
            data: JSON string with the fields to update, e.g.:
                  '{"Lead_Status": "Contacted", "Phone": "11999998888"}'
        """
        try:
            record_data = json.loads(data) if isinstance(data, str) else data
        except json.JSONDecodeError as e:
            return json.dumps({"error": True, "message": f"Invalid JSON data: {e}"})

        body = {"data": [record_data]}
        result = await zoho_request(
            "crm", "PUT", f"/{module}/{record_id}", json_body=body
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_search_by_phone(
        module: str,
        phone: str,
    ) -> str:
        """
        Search Zoho CRM records by phone number. Searches both Phone and Mobile fields.

        Args:
            module: CRM module name (e.g., Leads, Contacts)
            phone: Phone number to search for (will search with starts_with)
        """
        # Clean phone - remove common formatting
        clean_phone = phone.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")

        # Try exact phone match first, then mobile
        criteria = f"((Phone:equals:{clean_phone})or(Mobile:equals:{clean_phone}))"
        params = {"criteria": criteria, "per_page": 10}

        result = await zoho_request("crm", "GET", f"/{module}/search", params=params)

        # If no results with equals, try starts_with with last 8 digits
        if isinstance(result, dict) and result.get("data") is None and len(clean_phone) >= 8:
            short_phone = clean_phone[-8:]
            criteria = f"((Phone:starts_with:{short_phone})or(Mobile:starts_with:{short_phone}))"
            params = {"criteria": criteria, "per_page": 10}
            result = await zoho_request("crm", "GET", f"/{module}/search", params=params)

        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_search_by_email(
        module: str,
        email: str,
    ) -> str:
        """
        Search Zoho CRM records by email address.

        Args:
            module: CRM module name (e.g., Leads, Contacts)
            email: Email address to search for
        """
        criteria = f"(Email:equals:{email.strip()})"
        params = {"criteria": criteria, "per_page": 10}
        result = await zoho_request("crm", "GET", f"/{module}/search", params=params)
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_get_related_records(
        module: str,
        record_id: str,
        related_module: str,
        per_page: int = 20,
        page: int = 1,
    ) -> str:
        """
        Get related records for a Zoho CRM record.

        Args:
            module: Parent module name (e.g., Contacts, Accounts)
            record_id: Parent record ID
            related_module: Related module name (e.g., Deals, Notes, Activities)
            per_page: Records per page (max 200)
            page: Page number
        """
        params = {"per_page": min(per_page, 200), "page": page}
        result = await zoho_request(
            "crm",
            "GET",
            f"/{module}/{record_id}/{related_module}",
            params=params,
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_get_tags(module: str) -> str:
        """
        Get all tags available for a Zoho CRM module.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals)
        """
        result = await zoho_request(
            "crm", "GET", "/settings/tags", params={"module": module}
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_get_users(
        type: str = "AllUsers",
        per_page: int = 50,
        page: int = 1,
    ) -> str:
        """
        Get Zoho CRM users.

        Args:
            type: User type filter: AllUsers, ActiveUsers, DeactiveUsers, AdminUsers
            per_page: Records per page (max 200)
            page: Page number
        """
        params = {"type": type, "per_page": min(per_page, 200), "page": page}
        result = await zoho_request("crm", "GET", "/users", params=params)
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_get_notes(
        module: str,
        record_id: str,
        per_page: int = 20,
        page: int = 1,
    ) -> str:
        """
        Get notes attached to a Zoho CRM record.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals)
            record_id: The record ID
            per_page: Records per page
            page: Page number
        """
        params = {"per_page": min(per_page, 200), "page": page}
        result = await zoho_request(
            "crm", "GET", f"/{module}/{record_id}/Notes", params=params
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_crm_create_note(
        module: str,
        record_id: str,
        title: str,
        content: str,
    ) -> str:
        """
        Create a note on a Zoho CRM record.

        Args:
            module: CRM module name (e.g., Leads, Contacts, Deals)
            record_id: The record ID to attach the note to
            title: Note title
            content: Note content/body
        """
        body = {"data": [{"Note_Title": title, "Note_Content": content}]}
        result = await zoho_request(
            "crm", "POST", f"/{module}/{record_id}/Notes", json_body=body
        )
        return json.dumps(result, ensure_ascii=False, default=str)
