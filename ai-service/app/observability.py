"""Lightweight in-process metrics, exposed in Prometheus text format.

Wire this to OpenTelemetry -> Prometheus -> Grafana in production; the counters
below are the same signals you'd export (latency, tokens, cost, tool usage)."""
from __future__ import annotations

import threading
from typing import Dict

from .agent.schemas import InvestigationResult


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.investigations = 0
        self.llm_calls = 0
        self.tool_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost_usd = 0.0
        self.latency_ms_sum = 0
        self.tool_usage: Dict[str, int] = {}

    def observe(self, result: InvestigationResult) -> None:
        t = result.trace
        with self._lock:
            self.investigations += 1
            self.llm_calls += t.get("llm_calls", 0)
            self.tool_calls += t.get("tool_calls", 0)
            self.input_tokens += t.get("input_tokens", 0)
            self.output_tokens += t.get("output_tokens", 0)
            self.cost_usd += t.get("cost_usd", 0.0)
            self.latency_ms_sum += t.get("total_latency_ms", 0)
            for tc in result.tool_calls:
                self.tool_usage[tc.tool] = self.tool_usage.get(tc.tool, 0) + 1

    def prometheus(self) -> str:
        n = max(1, self.investigations)
        lines = [
            "# HELP copilot_investigations_total Total investigations run",
            "# TYPE copilot_investigations_total counter",
            f"copilot_investigations_total {self.investigations}",
            "# HELP copilot_llm_calls_total Total LLM calls",
            "# TYPE copilot_llm_calls_total counter",
            f"copilot_llm_calls_total {self.llm_calls}",
            "# HELP copilot_tool_calls_total Total tool calls",
            "# TYPE copilot_tool_calls_total counter",
            f"copilot_tool_calls_total {self.tool_calls}",
            "# HELP copilot_tokens_total Total tokens (in+out)",
            "# TYPE copilot_tokens_total counter",
            f"copilot_tokens_total {self.input_tokens + self.output_tokens}",
            "# HELP copilot_cost_usd_total Total LLM cost in USD",
            "# TYPE copilot_cost_usd_total counter",
            f"copilot_cost_usd_total {round(self.cost_usd, 6)}",
            "# HELP copilot_latency_ms_avg Average investigation latency (ms)",
            "# TYPE copilot_latency_ms_avg gauge",
            f"copilot_latency_ms_avg {round(self.latency_ms_sum / n, 2)}",
            "# HELP copilot_tool_invocations Per-tool invocation count",
            "# TYPE copilot_tool_invocations counter",
        ]
        for tool, count in sorted(self.tool_usage.items()):
            lines.append(f'copilot_tool_invocations{{tool="{tool}"}} {count}')
        return "\n".join(lines) + "\n"


METRICS = Metrics()
