"""LangGraph orchestration of the investigation.

Implements the same plan -> investigate -> synthesize workflow as a real
`langgraph.graph.StateGraph`, sharing a TypedDict state. It calls the SAME
`Toolbox` tools (via the Investigator's instrumented `_call`) and produces the
SAME `InvestigationResult`, so it is a drop-in alternative engine.

- mock mode: nodes run the deterministic shared phases (mock_investigate /
  mock_synthesize) so output is byte-for-byte identical to the native path.
- live mode: the investigate node runs a Claude tool loop; synthesize builds the
  structured result from `submit_root_cause`.

If `langgraph` is not importable this module is simply never used (the Investigator
falls back to the native loop) — see graph._select_engine.
"""
from __future__ import annotations

import json
from typing import Callable, List, Optional

try:  # 3.9-safe TypedDict
    from typing import TypedDict
except ImportError:  # pragma: no cover
    from typing_extensions import TypedDict

from langgraph.graph import END, START, StateGraph

from .. import config
from ..llm import LLM
from .graph import (
    SUBMIT_TOOL,
    SYSTEM,
    mock_investigate,
    mock_plan,
    mock_synthesize,
)
from .schemas import Evidence, InvestigationResult, RootCause, ToolCall
from .tools import TOOL_SPECS


class InvestigationState(TypedDict, total=False):
    question: str
    plan: List[str]
    findings: dict
    tool_calls: List[ToolCall]
    root_cause: Optional[dict]
    _usage: object
    result: InvestigationResult


def _build_graph(investigator, mock: bool):
    """Compile a StateGraph whose nodes close over the given Investigator."""

    def _record(calls: List[ToolCall]) -> Callable[[str, dict], dict]:
        return lambda name, args: investigator._call(calls, name, args)

    # ---- nodes ----------------------------------------------------------
    def plan_node(state: InvestigationState) -> dict:
        return {"plan": mock_plan(state["question"]), "tool_calls": []}

    def investigate_node(state: InvestigationState) -> dict:
        calls: List[ToolCall] = []
        if mock:
            findings = mock_investigate(_record(calls))
            return {"findings": findings, "tool_calls": calls, "root_cause": None}
        # live: Claude drives the tool loop over the same Toolbox
        findings, final, usage = _live_tool_loop(investigator, state["question"], calls)
        return {"findings": findings, "tool_calls": calls, "root_cause": final,
                "_usage": usage}

    def synthesize_node(state: InvestigationState) -> dict:
        question = state["question"]
        calls = state.get("tool_calls", [])
        if mock:
            result = mock_synthesize(question, state["findings"], calls)
        else:
            result = _live_synthesize(question, state.get("root_cause"), calls,
                                      state.get("_usage"))
        return {"result": result}

    g = StateGraph(InvestigationState)
    g.add_node("plan", plan_node)
    g.add_node("investigate", investigate_node)
    g.add_node("synthesize", synthesize_node)
    g.add_edge(START, "plan")
    g.add_edge("plan", "investigate")
    g.add_edge("investigate", "synthesize")
    g.add_edge("synthesize", END)
    return g.compile()


# ---- live helpers (Claude tool loop inside the investigate node) -----------
def _live_tool_loop(investigator, question: str, calls: List[ToolCall]):
    llm = LLM()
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
            out = investigator._call(calls, block.name, dict(block.input))
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(out)[:4000],
            })
        if final is not None:
            break
        if not tool_results:
            messages.append({"role": "user", "content": "Call submit_root_cause with your findings."})
            continue
        messages.append({"role": "user", "content": tool_results})

    return {"messages": len(messages)}, final, llm.usage


def _live_synthesize(question, final, calls, usage):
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
    trace = {
        "llm_calls": usage.llm_calls if usage else 0,
        "tool_calls": len(calls),
        "input_tokens": usage.input_tokens if usage else 0,
        "output_tokens": usage.output_tokens if usage else 0,
        "cost_usd": usage.cost_usd(config.MODEL) if usage else 0.0,
    }
    return InvestigationResult(
        question=question,
        root_cause=rc,
        timeline=final.get("timeline", []),
        tool_calls=calls,
        trace=trace,
    )


# ---- public entrypoint -----------------------------------------------------
def run_investigation(question: str, investigator) -> InvestigationResult:
    """Run the investigation through the compiled LangGraph and return the result."""
    app = _build_graph(investigator, mock=config.MOCK_MODE)
    final_state = app.invoke({"question": question})
    return final_state["result"]
