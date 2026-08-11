"""Logs MCP server for the AI Production Engineering Copilot.

Exposes a single ``search_logs`` tool over stdio that reads the payment-service
log fixtures under ``ai-service/data/logs`` and filters them by substring, log
level, and/or ISO-8601 start time.

Run:  python mcp-servers/logs/server.py   (speaks MCP over stdio)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

REPO_ROOT = Path(__file__).resolve().parents[2]
LOGS_DIR = REPO_ROOT / "ai-service" / "data" / "logs"

# Lines look like: "2026-08-09T14:15:02Z ERROR payment-service PaymentValidator - ..."
_LINE_RE = re.compile(
    r"^(?P<ts>\S+)\s+(?P<level>[A-Z]+)\s+(?P<rest>.*)$"
)
_KNOWN_LEVELS = {"TRACE", "DEBUG", "INFO", "WARN", "WARNING", "ERROR", "FATAL", "CRITICAL"}

server = MCPServer(
    name="logs",
    version="0.1.0",
    instructions=(
        "Search payment-service logs. The regression from release abc123 shows "
        "up as ERROR lines with reason=missing_currency and status=500."
    ),
)


def _parse_line(raw: str) -> dict[str, Any]:
    m = _LINE_RE.match(raw)
    if m and m.group("level") in _KNOWN_LEVELS:
        return {
            "timestamp": m.group("ts"),
            "level": m.group("level"),
            "message": m.group("rest"),
            "raw": raw,
        }
    # Line that doesn't fit the expected shape; keep it searchable anyway.
    return {"timestamp": None, "level": None, "message": raw, "raw": raw}


@server.tool()
def search_logs(
    query: str | None = None,
    level: str | None = None,
    since: str | None = None,
) -> dict[str, Any]:
    """Search payment-service log files with optional filters.

    Reads every ``*.log`` file under ``ai-service/data/logs`` and returns the
    matching lines (parsed into timestamp / level / message). All provided
    filters are ANDed together; omit an argument to skip that filter.

    Args:
        query: Case-insensitive substring the log line must contain
            (e.g. "missing_currency", "abc123", "Deployment").
        level: Log level to keep, case-insensitive (e.g. "ERROR", "WARN").
            "WARN" also matches "WARNING".
        since: ISO-8601 timestamp; only lines at or after this time are kept
            (e.g. "2026-08-09T14:15:00Z"). Lexicographic compare on the ISO
            string, correct for UTC "Z" timestamps.
    """
    q = query.lower() if query else None
    want_level = level.upper() if level else None

    def level_ok(line_level: str | None) -> bool:
        if want_level is None:
            return True
        if line_level is None:
            return False
        if line_level == want_level:
            return True
        # Treat WARN/WARNING and CRITICAL/FATAL as equivalent.
        aliases = {"WARN": {"WARNING"}, "WARNING": {"WARN"},
                   "CRITICAL": {"FATAL"}, "FATAL": {"CRITICAL"}}
        return line_level in aliases.get(want_level, set())

    results: list[dict[str, Any]] = []
    files_scanned: list[str] = []

    if LOGS_DIR.exists():
        for path in sorted(LOGS_DIR.rglob("*.log")):
            files_scanned.append(path.relative_to(REPO_ROOT).as_posix())
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            for raw in lines:
                if not raw.strip():
                    continue
                parsed = _parse_line(raw)
                if q is not None and q not in raw.lower():
                    continue
                if not level_ok(parsed["level"]):
                    continue
                if since is not None and (
                    parsed["timestamp"] is None or parsed["timestamp"] < since
                ):
                    continue
                entry = dict(parsed)
                entry["file"] = path.relative_to(REPO_ROOT).as_posix()
                results.append(entry)

    return {
        "filters": {"query": query, "level": level, "since": since},
        "files_scanned": files_scanned,
        "count": len(results),
        "entries": results,
    }


if __name__ == "__main__":
    server.run()
