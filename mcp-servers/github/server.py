"""GitHub MCP server for the AI Production Engineering Copilot.

Exposes source-code search, commit history, and PR creation as MCP tools over
stdio. Backed by the local fixtures in ``ai-service/data`` (source tree and
``commits.json``). ``create_pr`` is stubbed and performs no network I/O.

Run:  python mcp-servers/github/server.py   (speaks MCP over stdio)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

# ---------------------------------------------------------------------------
# Data location. Resolve relative to this file so the server works regardless
# of the current working directory (repo_root/mcp-servers/github/server.py ->
# repo_root/ai-service/data).
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "ai-service" / "data"
SOURCE_DIR = DATA_DIR / "source"
COMMITS_FILE = DATA_DIR / "commits.json"

server = MCPServer(
    name="github",
    version="0.1.0",
    instructions=(
        "Investigate the payment-service codebase: search source, inspect "
        "commits (e.g. the currency-validation regression in abc123), and open "
        "a (stubbed) pull request with a fix."
    ),
)


def _load_commits() -> list[dict[str, Any]]:
    if not COMMITS_FILE.exists():
        return []
    return json.loads(COMMITS_FILE.read_text(encoding="utf-8"))


@server.tool()
def search_code(query: str) -> dict[str, Any]:
    """Search the payment-service source tree for a substring.

    Scans every file under ``ai-service/data/source`` and returns each matching
    line with its file path (relative to the repo), 1-based line number, and the
    line text. Matching is case-insensitive substring matching.

    Args:
        query: Substring to look for (e.g. "currency", "PaymentException").
    """
    q = query.lower()
    matches: list[dict[str, Any]] = []
    if SOURCE_DIR.exists():
        for path in sorted(SOURCE_DIR.rglob("*")):
            if not path.is_file():
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            for lineno, line in enumerate(lines, start=1):
                if q in line.lower():
                    matches.append(
                        {"file": rel, "line": lineno, "snippet": line.strip()}
                    )
    return {"query": query, "count": len(matches), "matches": matches}


@server.tool()
def get_commit(sha: str) -> dict[str, Any]:
    """Return a single commit (message, author, timestamp, files, diff) by SHA.

    Prefix matching is supported, so "abc123" or a longer form both resolve.

    Args:
        sha: Full or prefix commit SHA (e.g. "abc123").
    """
    for commit in _load_commits():
        if commit["sha"] == sha or commit["sha"].startswith(sha):
            return {"found": True, "commit": commit}
    return {"found": False, "sha": sha, "reason": "no commit with that sha"}


@server.tool()
def list_commits(
    since: str | None = None, path_contains: str | None = None
) -> dict[str, Any]:
    """List commits, optionally filtered by time and touched file path.

    Args:
        since: ISO-8601 timestamp; only commits at or after this time are
            returned (e.g. "2026-08-08T00:00:00Z"). Lexicographic comparison on
            the ISO string, which is correct for UTC "Z" timestamps.
        path_contains: Only return commits that touch a file whose path contains
            this substring (e.g. "PaymentValidator", "pom.xml").
    """
    commits = _load_commits()
    result = []
    for commit in commits:
        if since is not None and commit.get("timestamp", "") < since:
            continue
        if path_contains is not None and not any(
            path_contains.lower() in f.lower() for f in commit.get("files", [])
        ):
            continue
        # Return a compact view; use get_commit for the full diff.
        result.append(
            {
                "sha": commit["sha"],
                "author": commit.get("author"),
                "timestamp": commit.get("timestamp"),
                "message": commit.get("message"),
                "files": commit.get("files", []),
            }
        )
    return {"count": len(result), "commits": result}


@server.tool()
def create_pr(title: str, body: str, branch: str) -> dict[str, Any]:
    """Open a pull request (STUBBED — no real network call is made).

    Deterministically derives a PR number from the branch/title so repeated
    investigations are reproducible, and returns a plausible GitHub URL.

    Args:
        title: PR title.
        body: PR description / body (markdown).
        branch: Head branch the PR would be opened from.
    """
    repo = "poocho/payment-service"
    number = 1000 + (abs(hash((branch, title))) % 9000)
    return {
        "stubbed": True,
        "number": number,
        "url": f"https://github.com/{repo}/pull/{number}",
        "state": "open",
        "title": title,
        "branch": branch,
        "base": "main",
        "body": body,
    }


if __name__ == "__main__":
    # Default transport is stdio.
    server.run()
