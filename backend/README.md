# AI Production Engineering Copilot — Backend

Authenticated API gateway (Java 17 / Spring Boot 3.3.x) that sits in front of the
Python AI service. It handles **JWT auth + RBAC**, serves a static incident feed,
and **proxies investigation / patch-lifecycle requests** to the AI service.

Domain: production incident investigation — payment `500` errors caused by a
currency-validation regression.

## Stack

- Spring Boot 3.3.4 — Web, Security, Actuator
- micrometer-registry-prometheus (`/actuator/prometheus`)
- io.jsonwebtoken (jjwt) 0.12.x for JWTs
- Group: `com.poocho.copilot`
- Targets **Java 17** bytecode (JDK 21 is used inside the Docker build image)

## Build & Run

There is **no local Maven** required. The **Dockerfile is the guaranteed build
path** — a multi-stage build that compiles with `maven:3.9-eclipse-temurin-21`
and runs on `eclipse-temurin:21-jre`.

### Docker (recommended)

```bash
# from the repo root
docker build -t copilot-backend ./backend

# run it (point AI_SERVICE_URL at your Python AI service)
docker run --rm -p 8080:8080 \
  -e AI_SERVICE_URL=http://host.docker.internal:8000 \
  -e JWT_SECRET=change-me-super-secret-demo-key-please-rotate-0123456789 \
  copilot-backend
```

The backend listens on `http://localhost:8080`.

### Local (if you have Maven or use the wrapper)

```bash
cd backend
./mvnw -DskipTests spring-boot:run   # or: mvn spring-boot:run
```

## Configuration

Set via environment variables (see `src/main/resources/application.yml`):

| Variable        | Default                                                        | Purpose                         |
| --------------- | ------------------------------------------------------------- | ------------------------------- |
| `AI_SERVICE_URL`| `http://localhost:8000`                                       | Downstream Python AI service    |
| `JWT_SECRET`    | `change-me-super-secret-demo-key-please-rotate-0123456789`    | HS256 signing key (>= 32 bytes) |
| `JWT_EXPIRY_MS` | `3600000` (1 hour)                                            | Token lifetime                  |

## Demo users (in-memory)

| Username   | Password   | Role           |
| ---------- | ---------- | -------------- |
| `engineer` | `engineer` | `ROLE_ENGINEER`|
| `admin`    | `admin`    | `ROLE_ADMIN`   |
| `viewer`   | `viewer`   | `ROLE_VIEWER`  |

## Endpoints

| Method | Path                              | Auth                     |
| ------ | --------------------------------- | ------------------------ |
| POST   | `/api/auth/login`                 | public                   |
| GET    | `/api/incidents`                  | any authenticated role   |
| POST   | `/api/investigate`                | ENGINEER or ADMIN        |
| POST   | `/api/patches/{id}/run-tests`     | ENGINEER or ADMIN        |
| POST   | `/api/patches/{id}/approve`       | ENGINEER or ADMIN        |
| POST   | `/api/patches/{id}/create-pr`     | ENGINEER or ADMIN        |
| GET    | `/actuator/health` `/info` `/prometheus` | public            |

- `401` for missing / invalid tokens, `403` for a valid token with the wrong role.
- The proxy endpoints return the AI service's JSON response body **verbatim**.

## Curl login flow

```bash
# 1) Log in -> { "token": "...", "role": "ROLE_ENGINEER" }
TOKEN=$(curl -s -X POST http://localhost:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"engineer","password":"engineer"}' | \
  sed -E 's/.*"token":"([^"]+)".*/\1/')

echo "$TOKEN"

# 2) List incidents (any authenticated role)
curl -s http://localhost:8080/api/incidents \
  -H "Authorization: Bearer $TOKEN"

# 3) Investigate (ENGINEER / ADMIN) — proxied to the AI service
curl -s -X POST http://localhost:8080/api/investigate \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Why are payments returning 500 errors?"}'

# 4) Patch lifecycle
curl -s -X POST http://localhost:8080/api/patches/PATCH-1/run-tests \
  -H "Authorization: Bearer $TOKEN"

curl -s -X POST http://localhost:8080/api/patches/PATCH-1/approve \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"approver":"engineer"}'

curl -s -X POST http://localhost:8080/api/patches/PATCH-1/create-pr \
  -H "Authorization: Bearer $TOKEN"
```

A `viewer` token calling `/api/investigate` receives `403 Forbidden`; a request
with no / an invalid token receives `401 Unauthorized`.

## Metrics

Prometheus scrape target:

```
GET http://localhost:8080/actuator/prometheus
```
