"""Structured contracts for the investigation output."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    source: str = Field(..., description="logs | source | commit | docs | incident")
    ref: str = Field(..., description="pointer, e.g. commit sha, file, doc citation, log time")
    detail: str


class ToolCall(BaseModel):
    tool: str
    args: dict
    latency_ms: int
    summary: str


class RootCause(BaseModel):
    summary: str
    confidence: int = Field(..., ge=0, le=100)
    evidence: List[Evidence] = []
    suggested_fix: str
    patch: Optional[str] = None


class InvestigationResult(BaseModel):
    question: str
    root_cause: RootCause
    timeline: List[str] = []
    tool_calls: List[ToolCall] = []
    # Observability trace — the "engineering project" difference.
    trace: dict = {}


class InvestigateRequest(BaseModel):
    question: str
