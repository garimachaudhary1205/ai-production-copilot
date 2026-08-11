"""Thin Anthropic wrapper with usage/cost accounting for observability."""
from __future__ import annotations

from typing import Dict, List, Optional

from . import config

# Approximate USD per 1M tokens. Adjust to your contracted rates.
_PRICING = {
    "claude-opus-4-8": (5.0, 25.0),
    "claude-sonnet-5": (3.0, 15.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
}


class Usage:
    def __init__(self) -> None:
        self.input_tokens = 0
        self.output_tokens = 0
        self.llm_calls = 0

    def add(self, in_tok: int, out_tok: int) -> None:
        self.input_tokens += in_tok
        self.output_tokens += out_tok
        self.llm_calls += 1

    def cost_usd(self, model: str) -> float:
        in_rate, out_rate = _PRICING.get(model, (5.0, 25.0))
        return round(self.input_tokens / 1e6 * in_rate + self.output_tokens / 1e6 * out_rate, 6)


class LLM:
    def __init__(self) -> None:
        self.usage = Usage()
        self._client = None
        if not config.MOCK_MODE:
            from anthropic import Anthropic  # imported lazily so mock mode needs no key
            self._client = Anthropic(api_key=config.ANTHROPIC_API_KEY)

    def messages(
        self,
        system: str,
        messages: List[dict],
        tools: Optional[List[dict]] = None,
        max_tokens: int = 1500,
    ):
        resp = self._client.messages.create(
            model=config.MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            tools=tools or [],
        )
        self.usage.add(resp.usage.input_tokens, resp.usage.output_tokens)
        return resp
