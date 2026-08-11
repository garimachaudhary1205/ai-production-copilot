"""Guardrails so the agent's tools cannot do harm.

- SQL guard: only single read-only SELECT statements pass. Everything that mutates
  or exfiltrates in bulk is rejected *before* it reaches the database.
- Secret redaction: strip anything that looks like a key/token from tool output
  before it is handed back to the model or shown in the UI.
- RBAC: a coarse role -> allowed-tools map (extend with real JWT scopes later).
"""
from __future__ import annotations

import re
from typing import List, Tuple

_WRITE_KEYWORDS = [
    "insert", "update", "delete", "drop", "truncate", "alter", "create",
    "grant", "revoke", "replace", "merge", "call", "exec", "execute",
    "copy", "vacuum", "attach", "pragma",
]


def is_safe_sql(sql: str) -> Tuple[bool, str]:
    """Return (allowed, reason). Allow exactly one read-only SELECT."""
    if not sql or not sql.strip():
        return False, "empty query"
    # Strip comments that could hide a second statement.
    cleaned = re.sub(r"(--[^\n]*)|(/\*.*?\*/)", " ", sql, flags=re.DOTALL).strip().rstrip(";")
    if ";" in cleaned:
        return False, "multiple statements are not allowed"
    lowered = cleaned.lower()
    if not (lowered.startswith("select") or lowered.startswith("with")):
        return False, "only SELECT queries are allowed"
    for kw in _WRITE_KEYWORDS:
        if re.search(rf"\b{kw}\b", lowered):
            return False, f"blocked keyword: {kw.upper()}"
    return True, "ok"


_SECRET_RE = re.compile(
    r"(?i)(sk-[a-z0-9]{8,}|bearer\s+[a-z0-9._\-]+|"
    r"(api[_-]?key|token|password|secret)\s*[=:]\s*\S+)"
)


def redact_secrets(text: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", text)


# Coarse RBAC. In production these map to JWT/OAuth scopes.
ROLE_TOOLS = {
    "viewer": {"search_logs", "search_docs", "search_incidents"},
    "engineer": {"search_logs", "search_docs", "search_incidents",
                 "search_source", "get_recent_commits", "execute_readonly_query"},
    "admin": {"*"},
}


def can_use_tool(role: str, tool: str) -> bool:
    allowed = ROLE_TOOLS.get(role, set())
    return "*" in allowed or tool in allowed
