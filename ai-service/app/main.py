"""FastAPI entrypoint: investigation API, human-in-the-loop actions,
security audit, and Prometheus-style observability."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from . import actions, config
from .agent.graph import Investigator, _select_engine
from .agent.schemas import InvestigateRequest, InvestigationResult
from .agent.tools import TOOL_SPECS
from .observability import METRICS
from .security import audit
from .streaming.kafka_consumer import RESULTS as STREAM_RESULTS
from .streaming.kafka_consumer import start_consumer
from .telemetry import setup_telemetry

app = FastAPI(title="AI Production Engineering Copilot", version="0.1.0")

# Build the index once at startup (docs ingestion + tool wiring).
_investigator = Investigator()


@app.on_event("startup")
def _startup() -> None:
    # Both are no-ops unless their env vars are set; never raise on boot.
    setup_telemetry(app)          # OTEL_EXPORTER_OTLP_ENDPOINT
    start_consumer(_investigator)  # KAFKA_BROKERS


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "mode": "mock" if config.MOCK_MODE else "live",
        "engine": _select_engine(),
        "model": config.MODEL,
        "tools": [t["name"] for t in TOOL_SPECS],
        "doc_chunks": len(_investigator.tools.retriever.chunks),
    }


@app.post("/investigate", response_model=InvestigationResult)
def investigate(req: InvestigateRequest) -> InvestigationResult:
    result = _investigator.run(req.question)
    METRICS.observe(result)
    # Register the proposed patch so the UI can drive the approval workflow.
    if result.root_cause.patch:
        patch = actions.propose(req.question, result.root_cause.patch, result.root_cause.summary)
        result.trace["patch_id"] = patch["id"]
    return result


@app.get("/rag/search")
def rag_search(q: str, k: int = 4) -> dict:
    return _investigator.tools.search_docs(q, k=k)


@app.get("/stream/results")
def stream_results() -> dict:
    """Results of investigations triggered by the optional Kafka incident stream."""
    return {"count": len(STREAM_RESULTS), "results": STREAM_RESULTS}


# ---- human-in-the-loop remediation -------------------------------------
class Approval(BaseModel):
    approver: str = "engineer@poocho.co"


@app.get("/patches/{pid}")
def get_patch(pid: str):
    return actions.get(pid) or {"error": "unknown patch"}


@app.post("/patches/{pid}/run-tests")
def run_tests(pid: str):
    return actions.run_tests(pid)


@app.post("/patches/{pid}/approve")
def approve(pid: str, body: Approval):
    return actions.approve(pid, body.approver)


@app.post("/patches/{pid}/create-pr")
def create_pr(pid: str):
    return actions.create_pr(pid)


# ---- security + observability ------------------------------------------
@app.get("/audit")
def audit_tail(n: int = 50) -> dict:
    return {"entries": audit.tail(n)}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    return METRICS.prometheus()


@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    return (Path(__file__).parent / "static" / "index.html").read_text()
