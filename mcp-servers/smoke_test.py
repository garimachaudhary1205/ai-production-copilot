"""Smoke test for the AI Copilot MCP servers.

Uses the MCP SDK's stdio *client* to launch each server as a subprocess over
stdio, initialize the MCP session, list its tools, and call one representative
tool. Proves the servers actually start and respond.

Run:  python mcp-servers/smoke_test.py
(uses the same Python interpreter that runs this script to launch each server)
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters, stdio_client

HERE = Path(__file__).resolve().parent
PYTHON = sys.executable  # launch servers with the same interpreter/venv

# Each entry: (label, server script, representative tool, arguments)
SERVERS: list[tuple[str, Path, str, dict[str, Any]]] = [
    ("github", HERE / "github" / "server.py", "get_commit", {"sha": "abc123"}),
    ("jira", HERE / "jira" / "server.py", "get_issue", {"id": "PAY-412"}),
    (
        "logs",
        HERE / "logs" / "server.py",
        "search_logs",
        {"query": "missing_currency", "level": "ERROR"},
    ),
    (
        "database",
        HERE / "database" / "server.py",
        "execute_readonly_query",
        {"sql": "SELECT status, COUNT(*) AS n FROM payments GROUP BY status"},
    ),
]


def _result_payload(result: Any) -> Any:
    """Pull a JSON-friendly payload out of a CallToolResult."""
    structured = getattr(result, "structured_content", None)
    if structured:
        return structured
    out = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text is None:
            out.append(repr(block))
            continue
        try:
            out.append(json.loads(text))
        except (json.JSONDecodeError, TypeError):
            out.append(text)
    return out[0] if len(out) == 1 else out


async def exercise(label: str, script: Path, tool: str, args: dict[str, Any]) -> bool:
    params = StdioServerParameters(command=PYTHON, args=[str(script)])
    print(f"\n=== {label}  ({script.name}) ===")
    try:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                info = await session.initialize()
                server_name = getattr(info.server_info, "name", label)
                print(f"  connected to server: {server_name}")

                tools = await session.list_tools()
                names = [t.name for t in tools.tools]
                print(f"  tools ({len(names)}): {', '.join(names)}")

                print(f"  calling {tool}({json.dumps(args)})")
                result = await session.call_tool(tool, args)
                payload = _result_payload(result)
                pretty = json.dumps(payload, indent=2, ensure_ascii=False)
                if len(pretty) > 1200:
                    pretty = pretty[:1200] + "\n  ... (truncated)"
                print("  result:")
                for line in pretty.splitlines():
                    print(f"    {line}")
        return True
    except Exception as exc:  # noqa: BLE001 - smoke test wants to report, not crash
        print(f"  FAILED: {type(exc).__name__}: {exc}")
        return False


async def guard_demo() -> bool:
    """Extra check: prove the database read-only guard rejects a write."""
    script = HERE / "database" / "server.py"
    params = StdioServerParameters(command=PYTHON, args=[str(script)])
    print("\n=== database read-only guard ===")
    bad = "DROP TABLE payments"
    try:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(
                    "execute_readonly_query", {"sql": bad}
                )
                payload = _result_payload(result)
                print(f"  call: execute_readonly_query({bad!r})")
                print(f"  result: {json.dumps(payload)}")
                ok = isinstance(payload, dict) and payload.get("allowed") is False
                print(f"  rejected as expected: {ok}")
                return ok
    except Exception as exc:  # noqa: BLE001
        print(f"  FAILED: {type(exc).__name__}: {exc}")
        return False


async def main() -> int:
    results = []
    for entry in SERVERS:
        results.append((entry[0], await exercise(*entry)))
    guard_ok = await guard_demo()
    results.append(("database-guard", guard_ok))

    print("\n=== summary ===")
    all_ok = True
    for label, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
        all_ok = all_ok and ok
    print(f"\n{'ALL SERVERS OK' if all_ok else 'SOME SERVERS FAILED'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
