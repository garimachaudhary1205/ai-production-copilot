"""Database MCP server for the AI Production Engineering Copilot.

Exposes a single ``execute_readonly_query`` tool over stdio that runs a query
against an in-memory SQLite ``payments`` table seeded with sample rows
(including NULL-currency FAILED rows that mirror the abc123 regression).

A strict read-only SQL guard is enforced BEFORE anything touches SQLite:
only a single SELECT/WITH statement is allowed. Anything that writes, alters,
uses multiple statements, or hides a statement in a comment is rejected with
``{"allowed": false, "reason": ...}``. SQLite is additionally opened with
``PRAGMA query_only = ON`` as defense in depth.

Run:  python mcp-servers/database/server.py   (speaks MCP over stdio)
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from mcp.server import MCPServer

server = MCPServer(
    name="database",
    version="0.1.0",
    instructions=(
        "Run read-only SQL against the payments table. FAILED rows with a NULL "
        "currency correspond to the missing_currency regression from abc123."
    ),
)

# ---------------------------------------------------------------------------
# In-memory seed data. ``:memory:`` databases are per-connection, so we keep a
# single shared connection for the life of the process.
# ---------------------------------------------------------------------------
_SEED_ROWS = [
    # id,       amount, currency, status,   created_at
    ("pay_9f21", 1299, "INR", "OK", "2026-08-09T14:02:11Z"),
    ("pay_9f22", 499, "USD", "OK", "2026-08-09T14:05:47Z"),
    ("pay_9f23", 2599, "INR", "OK", "2026-08-09T14:08:03Z"),
    ("pay_9f24", 999, "INR", "OK", "2026-08-09T14:12:15Z"),
    # The regression: requests without a currency now fail validation (HTTP 500).
    ("pay_9f25", 1799, None, "FAILED", "2026-08-09T14:15:02Z"),
    ("pay_9f26", 650, None, "FAILED", "2026-08-09T14:15:03Z"),
    ("pay_9f27", 4200, None, "FAILED", "2026-08-09T14:15:05Z"),
    ("pay_9f28", 1499, "USD", "OK", "2026-08-09T14:15:12Z"),
    ("pay_9f29", 3100, None, "FAILED", "2026-08-09T14:15:20Z"),
    ("pay_9f2a", 875, None, "FAILED", "2026-08-09T14:16:31Z"),
    ("pay_9f2d", 799, "INR", "OK", "2026-08-09T14:19:10Z"),
]


def _build_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE payments (
            id         TEXT PRIMARY KEY,
            amount     INTEGER NOT NULL,
            currency   TEXT,
            status     TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.executemany(
        "INSERT INTO payments (id, amount, currency, status, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        _SEED_ROWS,
    )
    conn.commit()
    # Defense in depth: after seeding, forbid writes at the engine level.
    conn.execute("PRAGMA query_only = ON")
    return conn


_DB = _build_db()

# ---------------------------------------------------------------------------
# Read-only SQL guard.
# ---------------------------------------------------------------------------
_FORBIDDEN = [
    "INSERT", "UPDATE", "DELETE", "DROP", "TRUNCATE", "ALTER", "CREATE",
    "GRANT", "REVOKE", "REPLACE", "ATTACH", "DETACH", "PRAGMA", "VACUUM",
    "REINDEX", "ANALYZE", "MERGE", "UPSERT",
]
_FORBIDDEN_RE = re.compile(
    r"\b(" + "|".join(_FORBIDDEN) + r")\b", re.IGNORECASE
)


def check_readonly(sql: str) -> dict[str, Any]:
    """Return {"allowed": True} or {"allowed": False, "reason": ...}."""
    if sql is None or not sql.strip():
        return {"allowed": False, "reason": "empty query"}

    raw = sql.strip()

    # 1) No SQL comments at all -> prevents comment-hidden statements.
    if "--" in raw or "/*" in raw or "*/" in raw:
        return {
            "allowed": False,
            "reason": "SQL comments are not allowed (could hide statements)",
        }

    # 2) A single statement only. Allow one optional trailing semicolon.
    body = raw[:-1].rstrip() if raw.endswith(";") else raw
    if ";" in body:
        return {
            "allowed": False,
            "reason": "multiple statements are not allowed (found ';')",
        }
    if not body:
        return {"allowed": False, "reason": "empty query"}

    # 3) Must start with SELECT or WITH.
    first = body.lstrip("( \t\r\n")
    if not re.match(r"(?i)^(SELECT|WITH)\b", first):
        return {
            "allowed": False,
            "reason": "only SELECT or WITH (read-only) queries are allowed",
        }

    # 4) No write/DDL keywords anywhere.
    m = _FORBIDDEN_RE.search(body)
    if m:
        return {
            "allowed": False,
            "reason": f"forbidden keyword '{m.group(1).upper()}' is not allowed",
        }

    return {"allowed": True}


@server.tool()
def execute_readonly_query(sql: str) -> dict[str, Any]:
    """Execute a single read-only SQL query against the ``payments`` table.

    Only one SELECT/WITH statement is permitted. Writes, DDL, multiple
    statements, and comment-hidden statements are rejected up front with
    ``{"allowed": false, "reason": ...}`` (no SQL is sent to the engine).

    The ``payments`` table has columns: id, amount, currency, status,
    created_at. FAILED rows with a NULL currency represent the abc123
    missing_currency regression.

    Args:
        sql: A single read-only SQL query, e.g.
            "SELECT status, COUNT(*) FROM payments GROUP BY status".
    """
    verdict = check_readonly(sql)
    if not verdict["allowed"]:
        return {"allowed": False, "reason": verdict["reason"], "sql": sql}

    try:
        cur = _DB.execute(sql)
        columns = [d[0] for d in cur.description] if cur.description else []
        rows = [dict(zip(columns, r)) for r in cur.fetchall()]
    except sqlite3.Error as exc:
        return {
            "allowed": True,
            "error": f"sqlite error: {exc}",
            "sql": sql,
        }

    return {
        "allowed": True,
        "columns": columns,
        "row_count": len(rows),
        "rows": rows,
        "sql": sql,
    }


if __name__ == "__main__":
    server.run()
