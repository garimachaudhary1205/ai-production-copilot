# AI Production Engineering Copilot — Service

FastAPI service that investigates production incidents (logs + source + git + docs +
DB), performs root-cause analysis, and drives a fix through tests + human approval.

- **Runs fully offline** in a deterministic **mock mode** (no `ANTHROPIC_API_KEY`).
- Drives **Claude** for real tool-calling when `ANTHROPIC_API_KEY` is set.
- Investigation shape: **plan → investigate (tool loop) → synthesize**.

```bash
make setup                 # venv + deps (from repo root)
make run                   # boots on :8000 with NO external services required
make test                  # pytest
```

`make run` with no env vars and no external services still boots and investigates —
every optional integration below is guarded and defaults OFF.

---

## Orchestration engines

The same tools and the same `InvestigationResult` contract are produced by two engines:

| Engine | What it is |
| --- | --- |
| `langgraph` | A real `langgraph.graph.StateGraph` (`app/agent/langgraph_graph.py`) with nodes **plan → investigate → synthesize** sharing a `TypedDict` state. |
| `native` | The original in-process loop (`app/agent/graph.py`). |

Selection order (`COPILOT_ENGINE`):

- `COPILOT_ENGINE=langgraph` → LangGraph (falls back to native if not importable)
- `COPILOT_ENGINE=native` → native loop
- **unset (default)** → LangGraph if `langgraph` is installed, else native

The chosen engine is reported in `result.trace["engine"]`. Mock mode stays
byte-for-byte deterministic through either engine (the LangGraph nodes reuse the exact
same `mock_investigate` / `mock_synthesize` phases).

---

## Optional environment variables

All of these are **off by default**. Unset the var and the feature is disabled; the
service boots and investigates normally.

### `COPILOT_ENGINE` — orchestration engine
```bash
COPILOT_ENGINE=langgraph   # or: native   (default: langgraph if installed)
```

### `OTEL_EXPORTER_OTLP_ENDPOINT` — OpenTelemetry tracing
When set, `app/telemetry.py` configures a tracer provider with an OTLP exporter and
instruments FastAPI at startup. The investigation run and each tool call are wrapped in
spans (attributes: `tool.name`, `latency_ms`, `tokens`). When unset, every telemetry
call is a no-op — no OTel deps are required to boot.
```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317   # e.g. an OTel Collector / Jaeger
```

### `KAFKA_BROKERS` — incident stream
When set, a background daemon thread (started from FastAPI startup) consumes JSON
incidents from the `incidents` topic, runs an investigation for each, and appends the
result to an in-memory list exposed at **`GET /stream/results`**. When unset, the
consumer never starts.
```bash
KAFKA_BROKERS=localhost:9092
KAFKA_INCIDENTS_TOPIC=incidents           # optional, defaults to "incidents"

# Publish a sample incident to the topic:
KAFKA_BROKERS=localhost:9092 python scripts/publish_incident.py
KAFKA_BROKERS=localhost:9092 python scripts/publish_incident.py "Why is checkout slow?"
```

### `DATABASE_URL` — pgvector-backed retriever
When set, `app/rag/pgvector_store.py` chunks the docs, embeds each chunk, and stores
them in a Postgres **`doc_chunks`** table, then retrieves via vector similarity. The
retriever keeps the same interface as the in-memory `HybridRetriever` (`.chunks` list
and `.search(query, k) -> [(Chunk, score)]`), so nothing else changes.

**Embeddings:** to stay self-contained (no guaranteed embeddings API, no heavy ML
deps), each chunk is turned into a fixed-length dense vector via **feature hashing** of
its TF-weighted tokens (the hashing trick — a deterministic embedding). That vector is
stored in a pgvector `vector(256)` column and queried with the cosine-distance operator
`<=>`, i.e. real in-database vector search. If the `vector` extension is unavailable, it
falls back to a JSONB column and ranks in Python. Any connection/import failure degrades
gracefully to the default in-memory retriever.
```bash
DATABASE_URL=postgresql://user:pass@localhost:5432/copilot   # needs the pgvector extension
```

When `DATABASE_URL` is unset (the default) the in-memory `HybridRetriever`
(TF-IDF + BM25 hybrid) is used, exactly as before.

---

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | status, mode, model, tools, doc chunk count |
| POST | `/investigate` | run an investigation (returns `InvestigationResult`) |
| GET | `/rag/search?q=` | hybrid doc retrieval |
| GET | `/stream/results` | results from the optional Kafka incident stream |
| GET | `/metrics` | Prometheus-format metrics |
| GET | `/audit` | audit log tail |
| POST | `/patches/{id}/…` | human-in-the-loop run-tests / approve / create-pr |
| GET | `/` | dashboard |
