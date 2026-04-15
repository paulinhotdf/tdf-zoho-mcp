"""
Zoho Cliq Tools

All MCP tools for interacting with Zoho Cliq API v2.
"""

import json
import logging
from zoho_client import zoho_request

logger = logging.getLogger("zoho-mcp.cliq")


def register_cliq_tools(mcp):
    """Register all Zoho Cliq tools on the MCP server."""

    @mcp.tool()
    async def zoho_cliq_send_message(
        channel_name: str,
        text: str,
    ) -> str:
        """
        Send a message to a Zoho Cliq channel.

        Args:
            channel_name: The channel unique name (not display name)
            text: Message text to send
        """
        body = {"text": text}
        result = await zoho_request(
            "cliq", "POST", f"/channelsbyname/{channel_name}/message", json_body=body
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_cliq_send_direct_message(
        user_email: str,
        text: str,
    ) -> str:
        """
        Send a direct message to a Zoho Cliq user.

        Args:
            user_email: The user's email address
            text: Message text to send
        """
        body = {"text": text}
        result = await zoho_request(
            "cliq", "POST", f"/buddies/{user_email}/message", json_body=body
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_cliq_get_channels(
        limit: int = 50,
    ) -> str:
        """
        List all Zoho Cliq channels the user has access to.

        Args:
            limit: Maximum number of channels to return (max 100)
        """
        params = {"limit": min(limit, 100)}
        result = await zoho_request("cliq", "GET", "/channels", params=params)
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_cliq_get_messages(
        channel_name: str,
        limit: int = 30,
    ) -> str:
        """
        Get recent messages from a Zoho Cliq channel.

        Args:
            channel_name: The channel unique name
            limit: Number of messages to retrieve (max 100)
        """
        params = {"limit": min(limit, 100)}
        result = await zoho_request(
            "cliq", "GET", f"/channelsbyname/{channel_name}/message", params=params
        )
        return json.dumps(result, ensure_ascii=False, default=str)

    @mcp.tool()
    async def zoho_cliq_post_to_bot(
        bot_name: str,
        text: str,
    ) -> str:
        """
        Post a message to a Zoho Cliq bot.

        Args:
            bot_name: The bot unique name
            text: Message text to send to the bot
        """
        body = {"text": text}
        result = await zoho_request(
            "cliq", "POST", f"/bots/{bot_name}/message", json_body=body
        )
        return json.dumps(result, ensure_ascii=False, default=str)
