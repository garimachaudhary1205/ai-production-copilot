"""Central configuration. Reads .env, exposes paths and model settings."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "docs"
LOGS_DIR = DATA_DIR / "logs"
SOURCE_DIR = DATA_DIR / "source"
COMMITS_FILE = DATA_DIR / "commits.json"
INCIDENTS_FILE = DATA_DIR / "incidents.json"

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
MODEL = os.getenv("COPILOT_MODEL", "claude-opus-4-8").strip()
MAX_STEPS = int(os.getenv("COPILOT_MAX_STEPS", "8"))

# When no key is present we run a deterministic, offline investigation so the
# whole flow is demoable without network access or spend.
MOCK_MODE = ANTHROPIC_API_KEY == ""

# ---- optional infrastructure (all default OFF; guarded by env) ----------
# Orchestration engine: "langgraph" | "native" | "" (auto: langgraph if installed).
COPILOT_ENGINE = os.getenv("COPILOT_ENGINE", "").strip().lower()
# OpenTelemetry OTLP endpoint. When set, traces are exported; otherwise no-op.
OTEL_EXPORTER_OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
# Kafka bootstrap servers, e.g. "localhost:9092". When set, an incident consumer starts.
KAFKA_BROKERS = os.getenv("KAFKA_BROKERS", "").strip()
KAFKA_INCIDENTS_TOPIC = os.getenv("KAFKA_INCIDENTS_TOPIC", "incidents").strip()
# Postgres/pgvector connection string. When set, docs are retrieved from Postgres.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
