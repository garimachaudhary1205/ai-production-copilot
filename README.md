# AI Production Engineering Copilot

An **agentic AI platform that investigates production incidents** by correlating
application logs, source code, git history, service documentation and the database,
performs **root-cause analysis**, proposes a fix, and drives it through
**tests + human approval** before opening a PR. Nothing is auto-deployed.

> **Developer:** "Why are payments failing since 2:15 PM?"
> **Copilot:** *Deployment `abc123` added a validation check that rejects payment
> requests with a missing `currency`. 100% of post-deploy 5xx carry
> `reason=missing_currency`; errors started 4 min after the deploy; matches incident
> #127.* **Confidence 96%** — here's the patch. `[Run tests] [Approve] [Create PR]`

It runs **fully offline in a deterministic mock mode** (no API key needed) so you can
demo the entire flow, and drives **Claude (`claude-opus-4-8`)** for real tool-calling
when `ANTHROPIC_API_KEY` is set.

---

## Architecture

```
            ┌──────────────┐   Question
            │   Dashboard  │ ───────────────►  POST /investigate
            └──────────────┘
                   ▲                                  │
                   │ root cause + evidence            ▼
                   │ + patch + trace          ┌───────────────┐
                   └──────────────────────────│  Investigator │  plan → investigate → synthesize
                                              │   (agent loop) │
                                              └───────┬───────┘
                          ┌───────────────────────────┼───────────────────────────┐
                          ▼            ▼               ▼             ▼              ▼
                    search_logs   search_source   search_docs   get_commits   execute_readonly_query
                        (logs)      (code)         (RAG:         (git)         (DB, SELECT-only guard)
                                                hybrid+rerank)
                          └───────────────────────────┼───────────────────────────┘
                                                      ▼
                                       Evidence → RootCause(confidence, patch)
                                                      ▼
                              Human-in-the-loop:  run tests → approve → create PR
                                                      │
                                        Audit log + Prometheus /metrics
```

Tools are also exposed as standalone **MCP servers** (github / jira / logs / database)
under `mcp-servers/`, and the agent is orchestrated with **LangGraph**.

## Run it

**Full stack** (frontend + backend + AI service + Postgres/pgvector + Redis + Kafka +
Prometheus + Grafana), one command:

```bash
docker compose up --build
# frontend  http://localhost:3000   (login: engineer / engineer)
# backend   http://localhost:8080   (Spring Boot API + /actuator/prometheus)
# ai-service http://localhost:8000  (dashboard + /investigate + /metrics)
# prometheus http://localhost:9090     grafana http://localhost:3001 (admin/admin)
```

**Just the AI service** (fastest way to see an investigation, no Docker):

```bash
make setup        # venv + deps
make test         # tests, all offline
make eval         # benchmark → evaluation/results/latest.json
make run          # dashboard + API at http://localhost:8000
```

No API key required — it starts in **mock mode**. To use Claude:

```bash
cp ai-service/.env.example ai-service/.env   # add ANTHROPIC_API_KEY
```

Docker: `make docker` (or `docker compose up --build`).

## API

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/investigate` | Run an investigation → root cause + evidence + patch + trace |
| `GET`  | `/rag/search?q=` | Hybrid retrieval over the docs KB |
| `POST` | `/patches/{id}/run-tests` | Run the test suite for a proposed patch |
| `POST` | `/patches/{id}/approve` | **Human approval** (required before PR) |
| `POST` | `/patches/{id}/create-pr` | Open a PR — refuses without approval |
| `GET`  | `/audit` | Append-only audit trail of sensitive actions |
| `GET`  | `/metrics` | Prometheus metrics (latency, tokens, cost, tool usage) |
| `GET`  | `/health` | Mode, model, tools, indexed chunk count |

## What's implemented

Every layer in the spec is built and wired together:

- **Agentic RCA (LangGraph)** — a `StateGraph` **plan → investigate → synthesize** loop that
  calls read-only tools and emits a **structured** root cause (evidence, confidence, timeline,
  patch). Claude drives the loop in live mode via tool-calling; mock mode does the same real
  analysis deterministically. (`COPILOT_ENGINE=langgraph|native`.)
- **Hybrid RAG** — chunking → vector search **+** BM25 keyword search → score fusion →
  phrase-overlap rerank, with citations. In-memory by default; **pgvector**-backed when
  `DATABASE_URL` is set (real in-DB `<=>` cosine search) — same interface.
- **MCP servers** — github / jira / logs / database exposed over the MCP stdio protocol
  (`mcp-servers/`), with a passing smoke test.
- **Spring Boot gateway** — JWT auth + role-based access (ENGINEER/ADMIN/VIEWER) in front of
  the AI service; `/actuator/prometheus` for scraping.
- **React + TypeScript frontend** — login → incidents → investigate → the human-in-the-loop
  approval flow, with the confidence bar, evidence, patch diff, and trace tiles.
- **Security guardrails** — read-only SQL guard (blocks `DROP/DELETE/UPDATE/…` and stacked
  statements), secret redaction, RBAC, and an **append-only audit log**.
- **Human-in-the-loop** — the agent only *proposes*; a fix must pass tests **and** get human
  approval before a PR can be opened. Enforced server-side.
- **Observability** — OpenTelemetry tracing (optional OTLP export), per-run traces, and a
  Prometheus `/metrics` endpoint scraped into a provisioned **Grafana** dashboard.
- **Kafka incident stream** — optional consumer that investigates incidents published to a
  topic (`scripts/publish_incident.py` produces one).
- **Evaluation harness** — a labelled benchmark scoring root-cause accuracy, evidence recall,
  hallucination rate, tool success, latency and cost.
- **Infra** — `docker compose` for the whole stack; Terraform AWS stubs (ECS/RDS/Redis/S3/ALB).

### Latest benchmark (mock mode)

| metric | value |
|--------|-------|
| pass rate | 100% |
| root-cause accuracy | 1.00 |
| evidence recall | 1.00 |
| hallucination rate | 0.00 |
| tool success rate | 1.00 |
| avg confidence | 96 |

*(regenerate with `make eval`)*

## Repo layout

```
frontend/              React + TypeScript dashboard (Vite → nginx)
backend/               Spring Boot API gateway — JWT + RBAC, proxies to ai-service
ai-service/            FastAPI + LangGraph — the investigation engine
  app/agent/           investigation graph (native + langgraph), tools, schemas
  app/rag/             hybrid retriever + pgvector store
  app/security/        SQL guard, secret redaction, RBAC, audit log
  app/streaming/       optional Kafka incident consumer
  app/telemetry.py     OpenTelemetry setup   app/observability.py  Prometheus metrics
  app/actions.py       human-in-the-loop patch → tests → approval → PR
  data/                fixtures: logs, source, docs, commits, incidents
mcp-servers/           github / jira / logs / database MCP servers + smoke test
infrastructure/        prometheus, grafana provisioning, postgres init, otel, terraform
evaluation/            benchmark dataset + runner + results
docker-compose.yml     the whole stack, one command
```

## Live vs. mock

Nothing is required to run: with no `ANTHROPIC_API_KEY` the AI service runs a deterministic
**mock** investigation (real lookups over the fixtures) so the entire flow — dashboard, RCA,
approval, metrics — works offline. Set the key to have **Claude** drive the LangGraph tool
loop. Every optional dependency (pgvector, Kafka, OpenTelemetry) is env-gated and off by
default, so `make run` and `docker compose up` both work out of the box.
