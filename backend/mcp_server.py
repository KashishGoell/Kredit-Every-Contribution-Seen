"""Publishes the agents' tools as an MCP server.

Any MCP client (Claude Desktop, an IDE, another agent) can then call the same
tools the Credit Ledger agents use.

    pip install mcp
    python -m backend.mcp_server
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from . import tools

mcp = FastMCP("credit-ledger-tools")


@mcp.tool()
def search_messages(channel_suffix: str = "-help", since: str | None = None) -> list[dict]:
    """Search Teams channel messages (demo: synthetic data)."""
    return tools.teams_search_messages(channel_suffix, since)


@mcp.tool()
def find_activity(person_id: str, after: str, within_hours: int = 72, topic: str = "") -> list[dict]:
    """Pull requests a person merged on a topic within a time window."""
    return tools.devops_find_activity(person_id, after, within_hours, topic)


@mcp.tool()
def reviews_by(person_id: str) -> list[dict]:
    """Pull request reviews written by a person."""
    return tools.devops_reviews_by(person_id)


@mcp.tool()
def incidents_resolved_by(person_id: str) -> list[dict]:
    """Incidents a person resolved."""
    return tools.incidents_resolved_by(person_id)


if __name__ == "__main__":
    mcp.run()
