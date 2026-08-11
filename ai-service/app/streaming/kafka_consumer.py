"""Optional Kafka incident stream.

If KAFKA_BROKERS is set, `start_consumer(investigator)` launches a background daemon
thread that consumes JSON incidents from the `incidents` topic, runs an investigation
for each, and appends the result to an in-memory list exposed at GET /stream/results.

When KAFKA_BROKERS is absent (the default) the consumer never starts and the app boots
normally — kafka-python is imported lazily so it isn't even required to be installed.
"""
from __future__ import annotations

import json
import threading
from typing import List

from .. import config

# In-memory ring of recent stream results (swap for Postgres/Redis in production).
RESULTS: List[dict] = []
_MAX_RESULTS = 100
_started = False
_lock = threading.Lock()


def _record_result(incident: dict, result) -> None:
    entry = {
        "incident": incident,
        "question": result.question,
        "summary": result.root_cause.summary,
        "confidence": result.root_cause.confidence,
        "engine": result.trace.get("engine"),
        "tool_calls": len(result.tool_calls),
    }
    with _lock:
        RESULTS.append(entry)
        if len(RESULTS) > _MAX_RESULTS:
            del RESULTS[0]


def _consume_loop(investigator) -> None:
    from kafka import KafkaConsumer  # lazy import: only needed when streaming is on

    consumer = KafkaConsumer(
        config.KAFKA_INCIDENTS_TOPIC,
        bootstrap_servers=config.KAFKA_BROKERS.split(","),
        value_deserializer=lambda b: json.loads(b.decode("utf-8")),
        auto_offset_reset="latest",
        group_id="ai-copilot-investigator",
        enable_auto_commit=True,
    )
    for message in consumer:
        try:
            incident = message.value or {}
            question = incident.get("question") or "Investigate the reported incident."
            result = investigator.run(question)
            _record_result(incident, result)
        except Exception as exc:  # keep the consumer alive on a bad message
            RESULTS.append({"error": str(exc)})


def start_consumer(investigator) -> bool:
    """Start the background consumer if KAFKA_BROKERS is configured. Returns True if started."""
    global _started
    if not config.KAFKA_BROKERS or _started:
        return False
    try:
        import kafka  # noqa: F401  - fail fast & gracefully if not installed
    except Exception:
        return False
    thread = threading.Thread(target=_consume_loop, args=(investigator,),
                              name="kafka-incident-consumer", daemon=True)
    thread.start()
    _started = True
    return True
