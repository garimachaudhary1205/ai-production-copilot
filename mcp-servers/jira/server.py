"""Jira MCP server for the AI Production Engineering Copilot.

Exposes issue search and lookup as MCP tools over stdio, backed by a small
local fixture (``issues.json``) of tickets tied to the payment incident
(PAY-412 -> incident #127 -> commit abc123).

Run:  python mcp-servers/jira/server.py   (speaks MCP over stdio)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

# Fixture lives alongside this server file.
ISSUES_FILE = Path(__file__).resolve().parent / "issues.json"

server = MCPServer(
    name="jira",
    version="0.1.0",
    instructions=(
        "Look up payment-incident tickets. PAY-412 tracks the currency "
        "validation regression and links to incident #127 and commit abc123."
    ),
)


def _load_issues() -> list[dict[str, Any]]:
    if not ISSUES_FILE.exists():
        return []
    return json.loads(ISSUES_FILE.read_text(encoding="utf-8"))


def _matches(issue: dict[str, Any], q: str) -> bool:
    haystack_parts = [
        issue.get("id", ""),
        issue.get("title", ""),
        issue.get("status", ""),
        issue.get("assignee", ""),
        issue.get("description", ""),
        " ".join(issue.get("labels", [])),
        " ".join(issue.get("comments", [])),
        str(issue.get("linked_incident", "")),
        " ".join(issue.get("linked_commits", [])),
    ]
    return q in " ".join(haystack_parts).lower()


@server.tool()
def search_issues(query: str) -> dict[str, Any]:
    """Search Jira issues by free text.

    Matches (case-insensitive substring) against id, title, status, assignee,
    labels, description, comments, and linked incident/commit references.
    Returns compact hits; use get_issue for full detail.

    Args:
        query: Text to search for (e.g. "currency", "abc123", "incident 127").
    """
    q = query.lower()
    hits = []
    for issue in _load_issues():
        if _matches(issue, q):
            hits.append(
                {
                    "id": issue["id"],
                    "title": issue.get("title"),
                    "status": issue.get("status"),
                    "priority": issue.get("priority"),
                    "linked_incident": issue.get("linked_incident"),
                    "labels": issue.get("labels", []),
                }
            )
    return {"query": query, "count": len(hits), "issues": hits}


@server.tool()
def get_issue(id: str) -> dict[str, Any]:
    """Fetch a single Jira issue by key, including description and comments.

    Args:
        id: Issue key, case-insensitive (e.g. "PAY-412").
    """
    key = id.strip().upper()
    for issue in _load_issues():
        if issue.get("id", "").upper() == key:
            return {"found": True, "issue": issue}
    return {"found": False, "id": id, "reason": "no issue with that key"}


if __name__ == "__main__":
    server.run()
