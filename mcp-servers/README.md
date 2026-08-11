# AI Copilot MCP Servers

Investigation tools for the **AI Production Engineering Copilot**, exposed as
standalone [Model Context Protocol](https://modelcontextprotocol.io) (MCP)
servers instead of being hardcoded into the agent.

The running scenario: the payment service is returning **HTTP 500**s. A
currency-validation regression shipped in deploy **`abc123`** (see
`PaymentValidator.java`), it mirrors past **incident #127**, and it is tracked
in Jira as **PAY-412**. These four servers give an AI agent the tools to
investigate that incident end to end: read the code and commits, read the
ticket, read the logs, and query the payments data.

## What MCP is (here)

MCP is an open protocol that lets an AI agent (the *client / host*) talk to
external tools (the *servers*) over a well-defined JSON-RPC interface. Each
server advertises a list of typed **tools**; the agent calls them by name with
JSON arguments and gets structured results back.

The point is decoupling: the agent doesn't need GitHub/Jira/logging/database
integrations compiled into it. It just speaks MCP. You can add, swap, or
sandbox a capability by starting or stopping a server — the agent code doesn't
change.

**Transport.** Every server here communicates over **stdio**. The agent
launches the server as a subprocess and exchanges MCP messages over the child
process's stdin/stdout. (This is why `stdout` is reserved for the protocol —
the servers never `print()` to it.) Nothing binds a network port.

Built with the official MCP Python SDK (`pip install mcp`, verified against
**mcp 2.x**), using its high-level `mcp.server.MCPServer` API (FastMCP-style
`@server.tool()` decorators) and `server.run()` stdio transport.

## Servers and tools

| Server | Script | Tool | Purpose |
| --- | --- | --- | --- |
| **github** | `github/server.py` | `search_code(query)` | Substring search of the payment-service source tree; returns `file` / `line` / `snippet`. |
| | | `get_commit(sha)` | Full commit (message, author, timestamp, files, diff) by full or prefix SHA. |
| | | `list_commits(since?, path_contains?)` | Commit history, optionally filtered by ISO time and touched file path. |
| | | `create_pr(title, body, branch)` | **Stubbed** PR creation — returns a PR number + URL, no network I/O. |
| **jira** | `jira/server.py` | `search_issues(query)` | Free-text search over the local ticket fixture. |
| | | `get_issue(id)` | Full issue (description, comments, links) by key, e.g. `PAY-412`. |
| **logs** | `logs/server.py` | `search_logs(query?, level?, since?)` | Read `ai-service/data/logs/*.log`, filter by substring, level, and/or ISO start time. |
| **database** | `database/server.py` | `execute_readonly_query(sql)` | Run **one read-only** SELECT/WITH against an in-memory `payments` table. |

### Data sources

The github, logs, and commit tools read the existing fixtures under
`ai-service/data` (resolved relative to the repo root, so CWD doesn't matter):

- `ai-service/data/source/**/*.java` — source tree
- `ai-service/data/commits.json` — commit history (includes `abc123`)
- `ai-service/data/logs/*.log` — service logs

Jira uses a small local fixture, `jira/issues.json` (PAY-412 → incident #127 →
commit `abc123`, plus a retro ticket PAY-127 and a follow-up PAY-388).

The database is seeded in-memory at startup with sample `payments` rows,
including NULL-currency `FAILED` rows that correspond to the regression.

### Read-only SQL guard (database server)

`execute_readonly_query` enforces read-only access **before** any SQL reaches
SQLite. A query is rejected with `{"allowed": false, "reason": ...}` unless it
is a single `SELECT`/`WITH` statement. It rejects:

- writes / DDL — `INSERT`, `UPDATE`, `DELETE`, `DROP`, `TRUNCATE`, `ALTER`,
  `CREATE`, `GRANT`, `REVOKE`, `PRAGMA`, `ATTACH`, `VACUUM`, … (whole-word, so
  a column like `created_at` is fine)
- multiple statements (a stray `;`)
- comment-hidden statements (`--`, `/* */`)
- anything that doesn't start with `SELECT` or `WITH`

As defense in depth, the SQLite connection is opened with
`PRAGMA query_only = ON` after seeding.

## Requirements

- Python **≥ 3.10** (built/verified on 3.12)
- `pip install -r requirements.txt` (just `mcp`; everything else is stdlib)

## Running a server

Each server speaks MCP over stdio, so running it directly just waits for a
client on stdin (that's expected — there's no human-facing output):

```bash
python mcp-servers/github/server.py
python mcp-servers/jira/server.py
python mcp-servers/logs/server.py
python mcp-servers/database/server.py
```

Normally you don't run them by hand — an MCP client launches them (see below).

## Verifying (smoke test)

`smoke_test.py` uses the MCP SDK's stdio **client** to launch each server as a
subprocess, initialize the session, list its tools, and call one tool. It also
proves the database guard rejects a write.

```bash
cd mcp-servers
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python smoke_test.py
```

Expected tail:

```
=== summary ===
  PASS  github
  PASS  jira
  PASS  logs
  PASS  database
  PASS  database-guard

ALL SERVERS OK
```

## Example MCP client config

Most MCP hosts (Claude Desktop, IDE agents, etc.) take an `mcpServers` mapping.
Point each entry at the server script via stdio. Use absolute paths (or your
host's project-relative convention), and prefer the venv's Python:

```json
{
  "mcpServers": {
    "github": {
      "command": "/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/.venv/bin/python",
      "args": ["/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/github/server.py"]
    },
    "jira": {
      "command": "/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/.venv/bin/python",
      "args": ["/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/jira/server.py"]
    },
    "logs": {
      "command": "/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/.venv/bin/python",
      "args": ["/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/logs/server.py"]
    },
    "database": {
      "command": "/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/.venv/bin/python",
      "args": ["/Users/diljotsingh/Desktop/ai-copilot/mcp-servers/database/server.py"]
    }
  }
}
```

### Via Docker

A single shared image runs any server (pass the script as the command arg).
Build from the **repo root** so the `ai-service/data` fixtures are included:

```bash
docker build -t ai-copilot-mcp -f mcp-servers/Dockerfile .
docker run -i --rm ai-copilot-mcp mcp-servers/logs/server.py
```

`-i` keeps stdin attached, which MCP-over-stdio requires. As an `mcpServers`
entry:

```json
{
  "mcpServers": {
    "logs": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "ai-copilot-mcp", "mcp-servers/logs/server.py"]
    }
  }
}
```
