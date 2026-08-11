#!/usr/bin/env python3
"""Evaluate the investigator against a labelled benchmark.

Metrics reported:
- root_cause_accuracy: expected terms present in the summary
- evidence_recall:     fraction of expected evidence sources produced
- hallucination_rate:  fraction of evidence refs NOT grounded in the fixtures
- tool_success_rate:   tool calls that returned without error
- avg_latency_s, avg_cost_usd, avg_confidence

Usage:  python evaluation/run.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AI = ROOT / "ai-service"
sys.path.insert(0, str(AI))

from app import config                       # noqa: E402
from app.agent.graph import Investigator     # noqa: E402


def grounded_refs() -> set:
    """Everything an evidence ref is allowed to point at."""
    refs = set()
    commits = json.loads(config.COMMITS_FILE.read_text())
    refs |= {c["sha"] for c in commits}
    refs |= {f"deploy {c['sha']}" for c in commits}
    incidents = json.loads(config.INCIDENTS_FILE.read_text())
    refs |= {f"#{i['id']}" for i in incidents}
    for doc in config.DOCS_DIR.glob("*.md"):
        refs.add(doc.name)
    for log in config.LOGS_DIR.glob("*.log"):
        for line in log.read_text().splitlines():
            refs.add(line.split(" ", 1)[0])  # timestamp
    return refs


def is_grounded(ref: str, grounded: set) -> bool:
    if ref in grounded:
        return True
    # doc citations look like "payment-service.md#Heading"
    return any(ref.startswith(g) or g.startswith(ref.split("#")[0]) for g in grounded if g.endswith(".md"))


def main() -> int:
    data = json.loads((ROOT / "evaluation" / "dataset.json").read_text())
    cases = data["cases"]
    grounded = grounded_refs()
    inv = Investigator()

    rc_acc = ev_recall = halluc = tool_ok = 0.0
    lat = cost = conf = 0.0
    per_case = []

    for case in cases:
        r = inv.run(case["question"])
        rc = r.root_cause
        summ = rc.summary.lower() + " " + " ".join(e.detail.lower() for e in rc.evidence)

        terms_hit = sum(1 for t in case["expect_root_cause_terms"] if t.lower() in summ)
        acc = terms_hit / len(case["expect_root_cause_terms"])

        got_sources = {e.source for e in rc.evidence}
        want_sources = set(case["expect_evidence_sources"])
        recall = len(got_sources & want_sources) / len(want_sources)

        refs = [e.ref for e in rc.evidence]
        bad = [ref for ref in refs if not is_grounded(ref, grounded)]
        hrate = len(bad) / len(refs) if refs else 0.0

        tools = r.tool_calls
        ok = sum(1 for tc in tools if "error" not in tc.summary.lower())
        trate = ok / len(tools) if tools else 1.0

        commit_ok = any(e.ref == case["expect_commit"] for e in rc.evidence)
        fix_ok = any(t.lower() in (rc.suggested_fix + (rc.patch or "")).lower()
                     for t in case["expect_fix_terms"])
        passed = acc >= 0.5 and recall >= 0.6 and rc.confidence >= case["min_confidence"] and commit_ok and fix_ok

        rc_acc += acc; ev_recall += recall; halluc += hrate; tool_ok += trate
        lat += r.trace.get("total_latency_ms", 0) / 1000
        cost += r.trace.get("cost_usd", 0.0)
        conf += rc.confidence
        per_case.append({"id": case["id"], "passed": passed, "accuracy": round(acc, 2),
                         "evidence_recall": round(recall, 2), "hallucination": round(hrate, 2),
                         "confidence": rc.confidence})

    n = len(cases)
    summary = {
        "mode": "mock" if config.MOCK_MODE else "live",
        "model": config.MODEL,
        "cases": n,
        "pass_rate": round(sum(1 for c in per_case if c["passed"]) / n, 3),
        "root_cause_accuracy": round(rc_acc / n, 3),
        "evidence_recall": round(ev_recall / n, 3),
        "hallucination_rate": round(halluc / n, 3),
        "tool_success_rate": round(tool_ok / n, 3),
        "avg_latency_s": round(lat / n, 3),
        "avg_cost_usd": round(cost / n, 6),
        "avg_confidence": round(conf / n, 1),
    }

    out = ROOT / "evaluation" / "results" / "latest.json"
    out.write_text(json.dumps({"summary": summary, "per_case": per_case}, indent=2))

    print("\n=== AI Copilot Evaluation ===")
    for k, v in summary.items():
        print(f"  {k:22} {v}")
    print(f"\n  wrote {out.relative_to(ROOT)}")
    print("  per-case:")
    for c in per_case:
        mark = "PASS" if c["passed"] else "FAIL"
        print(f"    [{mark}] {c['id']:7} acc={c['accuracy']} recall={c['evidence_recall']} "
              f"halluc={c['hallucination']} conf={c['confidence']}")
    return 0 if summary["pass_rate"] == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
