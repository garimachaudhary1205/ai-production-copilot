# AI Production Engineering Copilot — Frontend

React + TypeScript + Vite dashboard for the AI incident-investigation platform.
A developer asks a question like _"Why are payments failing since 2:15 PM?"_ and the
app renders a root-cause analysis with evidence, a confidence score, a suggested code
patch, and a human-in-the-loop approval flow (Run Tests → Approve → Create PR).

## Tech stack

- React 18 + TypeScript
- Vite 5 (dev server + build)
- No UI libraries — hand-written CSS matching the reference dark theme
- `fetch`-based API client with JWT Bearer auth

## Project structure

```
frontend/
├─ index.html
├─ vite.config.ts          # dev proxy: /api -> http://localhost:8080
├─ nginx.conf              # prod: serves SPA on :3000, proxies /api -> backend:8080
├─ Dockerfile              # multi-stage: node build -> nginx serve
├─ src/
│  ├─ main.tsx             # entry
│  ├─ App.tsx              # auth gate + header
│  ├─ api.ts               # fetch wrapper, token storage
│  ├─ types.ts             # API response types
│  ├─ styles.css           # dark theme
│  └─ components/
│     ├─ Login.tsx         # username/password -> /api/auth/login
│     ├─ Dashboard.tsx     # active incidents + investigate box
│     ├─ Investigation.tsx # root cause / evidence / timeline / patch / trace
│     ├─ ActionBar.tsx     # human-in-the-loop: run tests -> approve -> create PR
│     └─ Diff.tsx          # unified-diff renderer (green +, red -)
```

## Development

```bash
npm install
npm run dev
```

The dev server runs on **http://localhost:3000** and proxies `/api/*` to the
Spring Boot backend at `http://localhost:8080`. Start the backend separately.

### Demo users

| Username   | Password   | Role     | Can approve / create PR |
| ---------- | ---------- | -------- | ----------------------- |
| `engineer` | `engineer` | ENGINEER | yes                     |
| `admin`    | `admin`    | ADMIN    | yes                     |
| `viewer`   | `viewer`   | VIEWER   | no (read-only)          |

## Build

```bash
npm run build      # type-checks (tsc -b) then builds to dist/
npm run preview    # preview the production build locally
```

## Configuration

- `VITE_API_URL` — API base URL. Defaults to `/api`. In dev this is proxied to
  `localhost:8080`; in the Docker image nginx proxies `/api/` to `backend:8080`.

## Docker

Multi-stage build (node → nginx), serving on port **3000**:

```bash
docker build -t ai-copilot-frontend .
docker run -p 3000:3000 ai-copilot-frontend
```

The container serves the SPA and proxies `/api/` to `http://backend:8080/api/`,
so run it on the same Docker network as a service named `backend` (see the
repo-root `docker-compose.yml`).
