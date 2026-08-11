"""The investigation workflow.

Shape (LangGraph-compatible nodes): plan -> investigate (tool loop) -> synthesize.
Two execution backends share the same tools and output contract:

- live:  Claude drives the tool loop and emits a structured root cause.
- mock:  a deterministic investigator runs the same real lookups over the fixtures,
         so the end-to-end flow (and the dashboard) works offline with no key.
"""
from __future__ import annotations

import json
import time
from typing import List, Optional, Tuple

from .. import config
from ..llm import LLM
from ..telemetry import span
from .schemas import Evidence, InvestigationResult, RootCause, ToolCall
from .tools import TOOL_SPECS, Toolbox

SYSTEM = """You are an SRE incident investigator. Given a question about a production
problem, investigate using the provided read-only tools, then explain the ROOT CAUSE.

Method:
1. Pull the failing logs to establish the error signature and when it started.
2. Correlate with recent deployments/commits.
3. Confirm the mechanism in the source code and the service docs.
4. Check whether a past incident matches the pattern.
Only claim a root cause you can back with concrete evidence. When done, call
`submit_root_cause` exactly once with your findings, evidence, confidence and a fix.
Do not propose destructive actions; the fix is a suggested patch for human review."""

SUBMIT_TOOL = {
    "name": "submit_root_cause",
    "description": "Report the final root cause with evidence, confidence, fix and timeline.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "source": {"type": "string"},
                        "ref": {"type": "string"},
                        "detail": {"type": "string"},
                    },
                    "required": ["source", "ref", "detail"],
                },
            },
            "suggested_fix": {"type": "string"},
            "patch": {"type": "string"},
            "timeline": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["summary", "confidence", "evidence", "suggested_fix"],
    },
}


class Investigator:
    def __init__(self) -> None:
        self.tools = Toolbox()

    def run(self, question: str) -> InvestigationResult:
        started = time.perf_counter()
        engine = _select_engine()
        with span("investigation.run", {"question": question, "engine": engine,
                                        "mode": "mock" if config.MOCK_MODE else "live"}):
            if engine == "langgraph":
                from .langgraph_graph import run_investigation  # lazy: avoids hard dep
                result = run_investigation(question, self)
            elif config.MOCK_MODE:
                result = self._run_mock(question)
            else:
                result = self._run_live(question)
        result.trace["total_latency_ms"] = int((time.perf_counter() - started) * 1000)
        result.trace["mode"] = "mock" if config.MOCK_MODE else "live"
        result.trace["model"] = config.MODEL
        result.trace["engine"] = engine
        return result

    # ---- instrumented tool call ----------------------------------------
    def _call(self, calls: List[ToolCall], name: str, args: dict) -> dict:
        with span("tool.call", {"tool.name": name}) as sp:
            t0 = time.perf_counter()
            out = self.tools.call(name, args)
            latency = int((time.perf_counter() - t0) * 1000)
            summary = _summarize(name, out)
            calls.append(ToolCall(tool=name, args=args, latency_ms=latency, summary=summary))
            if sp is not None:
                sp.set_attribute("latency_ms", latency)
                sp.set_attribute("tokens", 0)  # tools do no LLM work; kept for span uniformity
                sp.set_attribute("tool.summary", summary)
        return out

    # ---- live (Claude drives the loop) ---------------------------------
    def _run_live(self, question: str) -> InvestigationResult:
        llm = LLM()
        calls: List[ToolCall] = []
        messages = [{"role": "user", "content": question}]
        tools = TOOL_SPECS + [SUBMIT_TOOL]
        final: Optional[dict] = None

        for _ in range(config.MAX_STEPS):
            resp = llm.messages(SYSTEM, messages, tools=tools, max_tokens=1600)
            messages.append({"role": "assistant", "content": resp.content})
            tool_results = []
            for block in resp.content:
                if getattr(block, "type", None) != "tool_use":
                    continue
                if block.name == "submit_root_cause":
                    final = block.input
                    break
                out = self._call(calls, block.name, dict(block.input))
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(out)[:4000],
                })
            if final is not None:
                break
            if not tool_results:  # model answered without a tool; nudge once
                messages.append({"role": "user", "content": "Call submit_root_cause with your findings."})
                continue
            messages.append({"role": "user", "content": tool_results})

        if final is None:
            final = {
                "summary": "Investigation did not converge within the step budget.",
                "confidence": 0, "evidence": [], "suggested_fix": "Escalate to a human.",
            }
        rc = RootCause(
            summary=final["summary"],
            confidence=int(final.get("confidence", 0)),
            evidence=[Evidence(**e) for e in final.get("evidence", [])],
            suggested_fix=final["suggested_fix"],
            patch=final.get("patch"),
        )
        return InvestigationResult(
            question=question,
            root_cause=rc,
            timeline=final.get("timeline", []),
            tool_calls=calls,
            trace={
                "llm_calls": llm.usage.llm_calls,
                "tool_calls": len(calls),
                "input_tokens": llm.usage.input_tokens,
                "output_tokens": llm.usage.output_tokens,
                "cost_usd": llm.usage.cost_usd(config.MODEL),
            },
        )

    # ---- mock (deterministic, still real analysis) ---------------------
    def _run_mock(self, question: str) -> InvestigationResult:
        calls: List[ToolCall] = []
        findings = mock_investigate(lambda name, args: self._call(calls, name, args))
        return mock_synthesize(question, findings, calls)


# ---- shared mock phases (reused by the native path and the LangGraph nodes) ----
# Splitting the deterministic investigation into plan -> investigate -> synthesize
# lets the LangGraph StateGraph reuse the EXACT same logic, so both engines produce
# an identical InvestigationResult offline.

def mock_plan(question: str) -> List[str]:
    """The deterministic investigation plan (also documents the tool order)."""
    return [
        "search_logs: locate the deployment boundary",
        "search_logs: pull post-deploy ERROR signature",
        "get_recent_commits: find the commit that touched PaymentValidator",
        "search_source: confirm the validation mechanism",
        "search_docs: check the currency contract",
        "search_incidents: match a past incident",
    ]


def mock_investigate(call) -> dict:
    """Run the deterministic tool sequence. `call(name, args) -> dict` records + executes.

    Returns the raw findings dict consumed by `mock_synthesize`.
    """
    deploy = call("search_logs", {"query": "Deployment finished"})
    deploy_time, release = _parse_deploy(deploy)
    since = deploy_time or "2026-08-09T14:00:00Z"

    errors = call("search_logs", {"level": "ERROR", "since": since})
    err_lines = errors.get("lines", [])
    missing = [l for l in err_lines if "missing_currency" in l]
    pct = int(round(100 * len(missing) / len(err_lines))) if err_lines else 0
    first_err = _first_time(err_lines)

    commits = call("get_recent_commits", {"path_contains": "PaymentValidator"})
    commit = commits["commits"][0] if commits.get("commits") else None

    call("search_source", {"query": "getCurrency"})
    docs = call("search_docs", {"query": "payment currency validation 500 missing"})
    incidents = call("search_incidents", {"query": "payment validation missing currency 500 regression"})
    past = incidents["incidents"][0] if incidents.get("incidents") else None

    gap_min = _minutes_between(deploy_time, first_err)
    return {
        "deploy_time": deploy_time, "release": release, "since": since,
        "err_lines": err_lines, "missing": missing, "pct": pct, "first_err": first_err,
        "commit": commit, "docs": docs, "past": past, "gap_min": gap_min,
    }


def mock_synthesize(question: str, f: dict, calls: List[ToolCall]) -> InvestigationResult:
    """Turn raw findings into the structured InvestigationResult (root cause + patch)."""
    deploy_time, release = f["deploy_time"], f["release"]
    err_lines, missing, pct = f["err_lines"], f["missing"], f["pct"]
    first_err, commit, docs, past, gap_min = (
        f["first_err"], f["commit"], f["docs"], f["past"], f["gap_min"])
    since = f["since"]

    evidence: List[Evidence] = []
    if pct:
        evidence.append(Evidence(source="logs", ref=first_err or since,
                                 detail=f"{pct}% of post-deploy 5xx failures carry reason=missing_currency."))
    if deploy_time and first_err:
        evidence.append(Evidence(source="logs", ref=f"deploy {release}",
                                 detail=f"Errors began ~{gap_min} min after deployment {release} finished."))
    if commit:
        evidence.append(Evidence(source="commit", ref=commit["sha"],
                                 detail=f"{commit['sha']} \"{commit['message']}\" modified PaymentValidator to throw when currency is null."))
    if docs.get("chunks"):
        # Prefer the chunk that actually explains the currency contract.
        best = next((c for c in docs["chunks"] if "optional" in c["text"].lower()),
                    docs["chunks"][0])
        evidence.append(Evidence(source="docs", ref=best["citation"],
                                 detail="Docs: currency is historically optional; some mobile clients omit it and rely on a server-side default."))
    if past:
        evidence.append(Evidence(source="incident", ref=f"#{past['id']}",
                                 detail=f"Past incident #{past['id']} \"{past['title']}\" — same pattern (validation change rejecting an optional field)."))

    confidence = _confidence(pct, bool(commit), bool(past), gap_min)
    summary = (
        f"Deployment {release} (commit {commit['sha'] if commit else '?'}) added a hard "
        "validation check that rejects payment requests when `currency` is missing. Mobile "
        "clients that omit currency and rely on the old server-side default now fail with "
        "HTTP 500 reason=missing_currency."
    )
    patch = (
        "--- a/src/main/java/com/poocho/payment/PaymentValidator.java\n"
        "+++ b/src/main/java/com/poocho/payment/PaymentValidator.java\n"
        "@@ public void validate(Payment payment) {\n"
        "-    if (payment.getCurrency() == null) {\n"
        "-        throw new PaymentException(\"missing_currency\");\n"
        "-    }\n"
        "+    if (payment.getCurrency() == null) {\n"
        "+        // Restore the historical default instead of hard-failing (see incident #127).\n"
        "+        payment.setCurrency(\"INR\");\n"
        "+    }\n"
        "     if (payment.getAmount() <= 0) {\n"
        "         throw new PaymentException(\"invalid_amount\");\n"
        "     }"
    )
    fix = ("Restore the server-side default for missing currency instead of throwing, then "
           "coordinate a mobile-client update to always send currency. Optionally roll back "
           f"{release} if the client fix is slow.")

    timeline = []
    if deploy_time:
        timeline.append(f"{deploy_time} — deployment {release} finished (healthcheck OK, contract not exercised).")
    if first_err:
        timeline.append(f"{first_err} — first payment 500 with reason=missing_currency.")
    timeline.append(f"error signature: {len(missing)}/{len(err_lines)} post-deploy errors are missing_currency.")

    return InvestigationResult(
        question=question,
        root_cause=RootCause(summary=summary, confidence=confidence, evidence=evidence,
                             suggested_fix=fix, patch=patch),
        timeline=timeline,
        tool_calls=calls,
        trace={"llm_calls": 0, "tool_calls": len(calls), "input_tokens": 0,
               "output_tokens": 0, "cost_usd": 0.0,
               "note": "mock mode — set ANTHROPIC_API_KEY to have Claude drive the loop."},
    )


# ---- engine selection ---------------------------------------------------
def langgraph_available() -> bool:
    try:
        import langgraph.graph  # noqa: F401
        return True
    except Exception:
        return False


def _select_engine() -> str:
    """native | langgraph. Env COPILOT_ENGINE overrides; default to langgraph if importable."""
    choice = config.COPILOT_ENGINE
    if choice == "native":
        return "native"
    if choice == "langgraph":
        return "langgraph" if langgraph_available() else "native"
    # default (unset): prefer langgraph when the dependency is installed
    return "langgraph" if langgraph_available() else "native"


# ---- helpers ------------------------------------------------------------
def _summarize(name: str, out: dict) -> str:
    if "error" in out:
        return out["error"]
    if name == "search_logs":
        return f"{out.get('count', 0)} log line(s)"
    if name == "search_source":
        return f"{out.get('count', 0)} source hit(s)"
    if name == "search_docs":
        cites = ", ".join(c["citation"] for c in out.get("chunks", [])[:3])
        return f"{out.get('count', 0)} chunk(s): {cites}"
    if name == "get_recent_commits":
        return f"{out.get('count', 0)} commit(s)"
    if name == "search_incidents":
        return f"{out.get('count', 0)} incident(s)"
    return "ok"


def _parse_deploy(out: dict) -> Tuple[Optional[str], str]:
    for line in out.get("lines", []):
        if "Deployment finished" in line:
            ts = line.split(" ", 1)[0]
            rel = "unknown"
            for tok in line.split():
                if tok.startswith("release="):
                    rel = tok.split("=", 1)[1]
            return ts, rel
    return None, "unknown"


def _first_time(lines: List[str]) -> Optional[str]:
    return lines[0].split(" ", 1)[0] if lines else None


def _minutes_between(a: Optional[str], b: Optional[str]) -> int:
    if not a or not b:
        return 0
    try:
        from datetime import datetime
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        return int((datetime.strptime(b, fmt) - datetime.strptime(a, fmt)).total_seconds() // 60)
    except Exception:
        return 0


def _confidence(pct: int, has_commit: bool, has_incident: bool, gap_min: int) -> int:
    score = 40
    score += int(pct * 0.35)          # strong error-signature signal
    if has_commit:
        score += 12
    if has_incident:
        score += 8
    if 0 <= gap_min <= 15:
        score += 8                     # tight deploy/error correlation
    return max(0, min(96, score))
