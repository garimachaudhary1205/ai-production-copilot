"""Publish a sample incident to the Kafka `incidents` topic.

Usage:
    KAFKA_BROKERS=localhost:9092 python scripts/publish_incident.py
    KAFKA_BROKERS=localhost:9092 python scripts/publish_incident.py "Why is checkout slow?"

Requires kafka-python and a running broker. The AI service (started with the same
KAFKA_BROKERS env) will consume the incident, investigate it, and expose the result
at GET /stream/results.
"""
from __future__ import annotations

import json
import os
import sys


def main() -> int:
    brokers = os.getenv("KAFKA_BROKERS", "").strip()
    if not brokers:
        print("KAFKA_BROKERS is not set. Example: KAFKA_BROKERS=localhost:9092")
        return 1

    topic = os.getenv("KAFKA_INCIDENTS_TOPIC", "incidents").strip()
    question = sys.argv[1] if len(sys.argv) > 1 else "Why are payments failing since 2:15 PM?"
    incident = {"question": question, "source": "publish_incident.py"}

    from kafka import KafkaProducer

    producer = KafkaProducer(
        bootstrap_servers=brokers.split(","),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    future = producer.send(topic, incident)
    future.get(timeout=10)
    producer.flush()
    print(f"published incident to '{topic}': {incident}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
