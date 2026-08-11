"""Human-in-the-loop remediation.

The agent only ever *proposes*. A fix moves through: proposed -> tests run ->
human approval -> PR created. Each transition is gated and audited. Nothing is
auto-deployed.
"""
from __future__ import annotations

import hashlib
from typing import Dict, Optional

from .security import audit

# In-memory store (swap for Postgres/Redis in production).
_PATCHES: Dict[str, dict] = {}


def _pid(patch: str) -> str:
    return hashlib.sha1(patch.encode()).hexdigest()[:10]


def propose(question: str, patch: str, summary: str) -> dict:
    pid = _pid(patch + question)
    _PATCHES[pid] = {
        "id": pid, "question": question, "summary": summary, "patch": patch,
        "status": "proposed", "tests": None, "approved_by": None, "pr_url": None,
    }
    audit.record("agent", "propose_patch", {"id": pid, "summary": summary})
    return _PATCHES[pid]


def get(pid: str) -> Optional[dict]:
    return _PATCHES.get(pid)


def run_tests(pid: str) -> dict:
    p = _PATCHES.get(pid)
    if not p:
        return {"error": "unknown patch"}
    # Stubbed CI: a real impl applies the patch in a sandbox and runs the suite.
    result = {"passed": 12, "failed": 0, "duration_s": 3.1, "ok": True}
    p["tests"] = result
    p["status"] = "tests_passed"
    audit.record("ci", "run_tests", {"id": pid, "result": result})
    return p


def approve(pid: str, approver: str) -> dict:
    p = _PATCHES.get(pid)
    if not p:
        return {"error": "unknown patch"}
    if not (p.get("tests") or {}).get("ok"):
        return {"error": "tests must pass before approval"}
    p["status"] = "approved"
    p["approved_by"] = approver
    audit.record(approver, "approve_patch", {"id": pid})
    return p


def create_pr(pid: str) -> dict:
    p = _PATCHES.get(pid)
    if not p:
        return {"error": "unknown patch"}
    if p["status"] != "approved":
        return {"error": "human approval required before opening a PR"}
    # Stubbed GitHub call (real impl: MCP github.create_pr).
    p["pr_url"] = f"https://github.com/poocho/payment-service/pull/{900 + len(_PATCHES)}"
    p["status"] = "pr_created"
    audit.record("agent", "create_pr", {"id": pid, "pr_url": p["pr_url"]})
    return p
