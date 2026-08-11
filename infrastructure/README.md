# Infrastructure & Observability

This directory holds everything needed to run the **AI Production Engineering
Copilot** as a full stack locally, plus observability wiring and AWS deployment
scaffolding.

## Bring the stack up

From the **repo root**:

```bash
docker compose up --build
```

To validate the compose file without starting anything:

```bash
docker compose config
```

Optionally provide an Anthropic key (without one, the ai-service runs in a
deterministic **mock** mode so the whole flow still works offline):

```bash
ANTHROPIC_API_KEY=sk-ant-... docker compose up --build
```

## URLs

| Service | URL | Notes |
| --- | --- | --- |
| Frontend (React/nginx) | http://localhost:3000 | The copilot UI |
| Backend (Spring Boot) | http://localhost:8080 | REST API; `/actuator/health`, `/actuator/prometheus` |
| AI service (FastAPI) | http://localhost:8000 | `/health`, `/metrics` (Prometheus text) |
| Prometheus | http://localhost:9090 | Metrics store; check **Status → Targets** |
| Grafana | http://localhost:3001 | Login `admin` / `admin` → dashboard **AI Copilot Overview** |

Data stores (in-network hostnames in parentheses): Postgres `localhost:5432`
(`postgres:5432`), Redis `localhost:6379` (`redis:6379`), Kafka host bootstrap
`localhost:29092` / in-network `kafka:9092`.

## What each piece does

### Application services
- **ai-service** — FastAPI copilot. Builds from `./ai-service`. Exposes
  `GET /metrics` (custom `copilot_*` Prometheus metrics) and `GET /health`.
  Reads `ANTHROPIC_API_KEY`, `COPILOT_MODEL`, `DATABASE_URL`, `REDIS_URL`,
  `KAFKA_BROKERS`.
- **backend** — Spring Boot API. Builds from `./backend`. Calls the ai-service
  via `AI_SERVICE_URL=http://ai-service:8000`. Exposes Actuator health +
  Prometheus endpoints.
- **frontend** — React app served by nginx. Builds from `./frontend`, on :3000.

### Backing stores
- **postgres** — `pgvector/pgvector:pg16`. Initialized by
  [`postgres/init.sql`](./postgres/init.sql): enables the `vector` extension and
  creates `doc_chunks` (RAG embeddings) + `payments` (demo domain). Data persists
  in the `pgdata` named volume.
- **redis** — `redis:7-alpine`, AOF persistence on.
- **zookeeper + kafka** — Confluent 7.6.0. Kafka advertises an INTERNAL listener
  (`kafka:9092`) for in-network clients and an EXTERNAL one (`localhost:29092`)
  for the host.

### Observability
- **prometheus** — scrapes `ai-service:8000/metrics` (5s) and
  `backend:8080/actuator/prometheus` (10s). Config:
  [`prometheus/prometheus.yml`](./prometheus/prometheus.yml).
- **grafana** — auto-provisioned with a Prometheus datasource
  ([`grafana/provisioning/datasources`](./grafana/provisioning/datasources)) and
  the **AI Copilot Overview** dashboard
  ([`grafana/provisioning/dashboards/copilot.json`](./grafana/provisioning/dashboards/copilot.json))
  with panels for `copilot_investigations_total`, `copilot_latency_ms_avg`,
  `copilot_tokens_total`, `copilot_cost_usd_total`, and `copilot_tool_invocations`
  (broken down by tool).
- **otel-collector** *(optional)* — `otel/opentelemetry-collector`. Receives OTLP
  on 4317/4318 and re-exports metrics on :8889 for Prometheus. Config:
  [`otel/otel-collector-config.yaml`](./otel/otel-collector-config.yaml). Comment
  the service out in `docker-compose.yml` to disable.

### Deployment scaffolding
- **terraform/** — AWS ECS Fargate + RDS + ElastiCache + S3 + ALB sketch.
  **Not applied.** See [`terraform/README.md`](./terraform/README.md).

## Directory layout

```
infrastructure/
├── README.md
├── prometheus/
│   └── prometheus.yml
├── grafana/
│   └── provisioning/
│       ├── datasources/datasource.yml
│       └── dashboards/
│           ├── dashboards.yml
│           └── copilot.json
├── postgres/
│   └── init.sql
├── otel/
│   └── otel-collector-config.yaml
└── terraform/
    ├── README.md
    ├── main.tf
    ├── variables.tf
    └── outputs.tf
```
