"""Investigation tools. Each tool is a read-only lookup over a data source.

In production these become MCP servers (github / jira / logs / database). Here they
read local fixtures so the whole flow runs offline. The Anthropic tool schemas are
generated from `TOOL_SPECS` so the agent loop and the LLM stay in sync.
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Dict, List, Optional

from .. import config
from ..rag.pgvector_store import build_retriever
from ..security import audit
from ..security.guard import is_safe_sql, redact_secrets


def _read_json(path) -> list:
    return json.loads(path.read_text()) if path.exists() else []


def _seed_db() -> sqlite3.Connection:
    """In-memory payments table so the DB tool has something read-only to query."""
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE payments (id TEXT, amount INT, currency TEXT, status TEXT, created_at TEXT)")
    rows = [
        ("pay_9f23", 2599, "INR", "OK", "2026-08-09T14:08:03Z"),
        ("pay_9f24", 999, "INR", "OK", "2026-08-09T14:12:15Z"),
        ("pay_9f25", 1299, None, "FAILED", "2026-08-09T14:15:02Z"),
        ("pay_9f26", 499, None, "FAILED", "2026-08-09T14:15:03Z"),
        ("pay_9f29", 1999, None, "FAILED", "2026-08-09T14:15:20Z"),
        ("pay_9f28", 1499, "USD", "OK", "2026-08-09T14:15:12Z"),
        ("pay_9f30", 799, None, "FAILED", "2026-08-09T14:23:19Z"),
    ]
    con.executemany("INSERT INTO payments VALUES (?,?,?,?,?)", rows)
    con.commit()
    return con


class Toolbox:
    """Holds indexed knowledge + the callable tools."""

    def __init__(self) -> None:
        # pgvector-backed if DATABASE_URL is set, else in-memory HybridRetriever (default).
        self.retriever = build_retriever(config.DOCS_DIR)
        self.commits = _read_json(config.COMMITS_FILE)
        self.incidents = _read_json(config.INCIDENTS_FILE)
        self.db = _seed_db()

    # ---- tools ----------------------------------------------------------
    def search_logs(self, query: str = "", level: Optional[str] = None, since: Optional[str] = None) -> dict:
        matches: List[str] = []
        for log_file in sorted(config.LOGS_DIR.glob("*.log")):
            for line in log_file.read_text().splitlines():
                if query and query.lower() not in line.lower():
                    continue
                if level and f" {level.upper()} " not in line:
                    continue
                if since and _log_time(line) and _log_time(line) < since:
                    continue
                matches.append(line)
        return {"count": len(matches), "lines": matches[:40]}

    def search_source(self, query: str) -> dict:
        hits: List[dict] = []
        for path in config.SOURCE_DIR.rglob("*.java"):
            lines = path.read_text().splitlines()
            for i, line in enumerate(lines):
                if query.lower() in line.lower():
                    rel = str(path.relative_to(config.SOURCE_DIR))
                    snippet = "\n".join(lines[max(0, i - 2): i + 3])
                    hits.append({"file": rel, "line": i + 1, "snippet": snippet})
        return {"count": len(hits), "hits": hits[:10]}

    def search_docs(self, query: str, k: int = 4) -> dict:
        results = self.retriever.search(query, k=k)
        return {
            "count": len(results),
            "chunks": [
                {"citation": c.citation, "score": s, "text": c.text[:600]}
                for c, s in results
            ],
        }

    def get_recent_commits(self, since: Optional[str] = None, path_contains: Optional[str] = None) -> dict:
        out = []
        for c in self.commits:
            if since and c["timestamp"] < since:
                continue
            if path_contains and not any(path_contains.lower() in f.lower() for f in c["files"]):
                continue
            out.append(c)
        return {"count": len(out), "commits": out}

    def search_incidents(self, query: str) -> dict:
        q = set(re.findall(r"[a-z0-9]+", query.lower()))
        scored = []
        for inc in self.incidents:
            hay = (inc["title"] + " " + inc["summary"] + " " + " ".join(inc["labels"])).lower()
            overlap = sum(1 for t in q if t in hay)
            if overlap:
                scored.append((overlap, inc))
        scored.sort(key=lambda x: x[0], reverse=True)
        return {"count": len(scored), "incidents": [i for _, i in scored[:5]]}

    def execute_readonly_query(self, sql: str) -> dict:
        """Run a single read-only SELECT. Mutations are rejected by the guard."""
        allowed, reason = is_safe_sql(sql)
        audit.record("agent", "execute_readonly_query", {"sql": sql, "allowed": allowed, "reason": reason})
        if not allowed:
            return {"error": f"query rejected: {reason}", "allowed": False}
        try:
            cur = self.db.execute(sql)
            rows = [dict(r) for r in cur.fetchall()[:50]]
        except sqlite3.Error as e:
            return {"error": redact_secrets(str(e)), "allowed": True}
        return {"allowed": True, "row_count": len(rows), "rows": rows}

    # ---- dispatch -------------------------------------------------------
    def call(self, name: str, args: dict) -> dict:
        fn = getattr(self, name, None)
        if not fn or name not in TOOL_NAMES:
            return {"error": f"unknown tool {name}"}
        return fn(**args)


def _log_time(line: str) -> Optional[str]:
    m = re.match(r"(\S+)", line)
    return m.group(1) if m else None


# Anthropic tool-use schemas (also documents the tool surface for humans).
TOOL_SPECS = [
    {
        "name": "search_logs",
        "description": "Search application logs. Filter by substring `query`, log `level` "
                       "(INFO/WARN/ERROR), and `since` (ISO timestamp).",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "level": {"type": "string"},
                "since": {"type": "string", "description": "ISO8601, e.g. 2026-08-09T14:00:00Z"},
            },
        },
    },
    {
        "name": "search_source",
        "description": "Grep the application source code for a substring; returns file, line, snippet.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "search_docs",
        "description": "Hybrid (vector + keyword) retrieval over the service documentation. "
                       "Returns cited chunks.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "k": {"type": "integer"}},
            "required": ["query"],
        },
    },
    {
        "name": "get_recent_commits",
        "description": "List git commits, optionally filtered by `since` (ISO) and `path_contains`.",
        "input_schema": {
            "type": "object",
            "properties": {
                "since": {"type": "string"},
                "path_contains": {"type": "string"},
            },
        },
    },
    {
        "name": "search_incidents",
        "description": "Search the past-incidents knowledge base for similar patterns.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "execute_readonly_query",
        "description": "Run a single read-only SQL SELECT against the payments database. "
                       "Writes/DDL are rejected by a guard. Use to quantify failures, e.g. "
                       "`SELECT currency, count(*) FROM payments WHERE status='FAILED' GROUP BY currency`.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
]

TOOL_NAMES = {spec["name"] for spec in TOOL_SPECS}
