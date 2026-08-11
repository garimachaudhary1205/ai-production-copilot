"""Smoke + behaviour tests for the offline investigation path."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.graph import Investigator          # noqa: E402
from app.rag.store import HybridRetriever          # noqa: E402
from app import config                             # noqa: E402


def test_rag_finds_payment_currency_doc():
    r = HybridRetriever().ingest_dir(config.DOCS_DIR)
    hits = r.search("payment currency validation 500", k=3)
    assert hits, "expected retrieval hits"
    cites = [c.citation for c, _ in hits]
    assert any("payment-service.md" in c for c in cites)


def test_investigation_identifies_root_cause():
    result = Investigator().run("Why are payments failing since 2:15 PM?")
    rc = result.root_cause
    assert "currency" in rc.summary.lower()
    assert rc.confidence >= 70
    assert rc.patch and "setCurrency" in rc.patch
    # Evidence spans multiple sources — the whole point of the copilot.
    sources = {e.source for e in rc.evidence}
    assert {"logs", "commit"}.issubset(sources)
    # Correlated the deploy commit that changed the validator.
    assert any(e.ref == "abc123" for e in rc.evidence)


def test_tools_were_invoked_and_traced():
    result = Investigator().run("Why are payments failing?")
    assert len(result.tool_calls) >= 4
    assert all(tc.latency_ms >= 0 for tc in result.tool_calls)
    assert result.trace["tool_calls"] == len(result.tool_calls)
