# Mission Control Panel

**English** | [Türkçe](README.tr.md)

[![CI](https://github.com/inciozyer/mission-control-panel/actions/workflows/ci.yml/badge.svg)](https://github.com/inciozyer/mission-control-panel/actions/workflows/ci.yml)

Real-time, map-based command & control dashboard for tracking units, UAVs and detected
targets. Built with FastAPI, PostgreSQL/PostGIS, WebSocket and React.

> **Status:** `v0.7.0`. All planned phases are complete, including live tracks from a
> [YOLO + Kalman drone tracker](https://github.com/inciozyer/drone-nesne-takibi); this release adds
> monitoring, renewable sessions, a security audit log and a production setup. See the [roadmap](#roadmap).

![Live demo](docs/images/demo.gif)

## Highlights
- Live tracks streamed over WebSocket (`/ws/live`): snapshot on connect, then one batch per tick
- Scenario-driven simulator: UAVs on patrol routes, ground units, wandering targets over Ankara
- Map symbols coloured by affiliation (friend / hostile / unknown), heading, trails, smooth movement
- Producers and consumers decoupled by a `MessageBus` interface, in-memory or Redis Pub/Sub ([ADR 0002](docs/adr/0002-message-bus-abstraction.md))
- Tracks, position history and events stored in PostgreSQL/PostGIS with Alembic migrations ([ADR 0003](docs/adr/0003-postgis-persistence-and-event-rules.md))
- Event log driven by rules: new / lost / reacquired tracks, UAV target detection, hostile proximity alerts with hysteresis
- Spatial API: tracks within a radius (`ST_DWithin` on geography), per-track position history
- Login with JWT and Argon2-hashed passwords; roles **operator / commander / admin** ([ADR 0004](docs/adr/0004-authentication-and-mission-workflow.md))
- Sessions that renew silently and can be ended at once: 10-minute access tokens, rotating refresh
  tokens in an `HttpOnly` cookie, reuse detection ([ADR 0009](docs/adr/0009-sessions-and-security-audit.md))
- Security audit log for administrators: sign-ins, failed attempts, role and account changes
- Mission planning on the map: draw a waypoint route and an operation zone, assign a UAV or unit
- Approval workflow: draft -> awaiting approval -> approved -> active -> completed, with rejection
  reasons, abort, and the four-eyes principle (nobody approves their own mission)
- Admin panel for users and roles; every mission change appears live for all users and in the event log
- Restricted areas (geofences): commanders draw them on the map; any track entering one raises an
  alert, critical for hostile tracks, with debouncing so border hovering does not flood the log
- Mission zone monitoring: the asset of an active mission leaving its zone raises a warning
- Replay: play back the last 5 to 60 minutes or a whole mission at 1x / 4x / 16x, with the
  event log following the playback time ([ADR 0005](docs/adr/0005-area-rules-replay-and-live-fan-out.md))
- Tested end to end with Playwright (two browsers: plan, review, live update) and load tested
  with 1,000 concurrent WebSocket clients ([results](docs/load-test.md))
- Real sensor input: my [YOLO + Kalman drone video tracker](https://github.com/inciozyer/drone-nesne-takibi) streams its tracks to `/ws/ingest`
  (API key, acknowledged batches); a small Python SDK projects image boxes to latitude/longitude
  from the camera pose and shows the camera footprint on the map ([ADR 0006](docs/adr/0006-external-tracker-ingest.md), [SDK](sdk/python/README.md))
- Observability: Prometheus metrics for delivery latency, connections, message rates and database
  writes, with a ready-made Grafana dashboard ([ADR 0008](docs/adr/0008-metrics.md))

![Restricted area alert](docs/images/geofence-alert.png)
![Replay](docs/images/replay.png)
![Tracks from a drone camera](docs/images/camera-tracks.png)
![Commander reviewing a mission](docs/images/mission-approval.png)

## Architecture

```mermaid
flowchart LR
    SIM["Simulator<br/>UAVs, units, targets"] --> BUS
    CAM["Drone camera tracker<br/>YOLO + Kalman + SDK"] -- "/ws/ingest" --> BUS
    BUS{{"MessageBus<br/>Redis Pub/Sub"}}
    BUS <--> RULES["Event engine and<br/>zone monitor"]
    BUS --> REC["Recorder"] --> DB[("PostgreSQL<br/>+ PostGIS")]
    BUS --> HUB["Live hub"] -- "WebSocket /ws/live" --> UI["React + Leaflet"]
    UI -- "REST /api/v1" --> API["FastAPI<br/>auth, missions, replay"] --> DB
    API --> BUS
    API -. "/metrics" .-> PROM["Prometheus"] --> GRAF["Grafana"]
```

Every producer and consumer talks only to the bus, so real tracks pass through the same rules,
recording and replay as simulated ones. The reasons behind the design are in the [ADRs](docs/adr/).

## Quick start

Requirements: Docker Desktop (or Docker Engine with Compose).

```bash
git clone https://github.com/inciozyer/mission-control-panel.git
cd mission-control-panel
cp .env.example .env
docker compose up --build
```

- Frontend: http://localhost:5173 (demo users below)
- API docs (Swagger): http://localhost:8000/docs
- Health check: http://localhost:8000/api/v1/health
- Latest tracks: http://localhost:8000/api/v1/tracks
- Event log: http://localhost:8000/api/v1/events
- Nearby tracks: http://localhost:8000/api/v1/tracks/near?lat=39.92&lon=32.85&radius_m=5000
- Track history: http://localhost:8000/api/v1/tracks/uav-01/history?minutes=10
- Replay data (last 15 min): http://localhost:8000/api/v1/replay
- Restricted areas: http://localhost:8000/api/v1/geofences
- Live stream: `ws://localhost:8000/ws/live`
- Tracker input: `ws://localhost:8000/ws/ingest` (header `X-API-Key: dev-ingest-key` in development)

### Feed tracks from a camera

```bash
pip install -e sdk/python
python -m c2_client.demo            # synthetic drone camera, no YOLO needed
```

A real tracker sends its confirmed tracks with a few lines of code; see the
[SDK README](sdk/python/README.md). Camera tracks are tagged **CAM** and the camera's ground
footprint is drawn in cyan.

### Demo users

Created automatically on first start in development (`SEED_DEMO_USERS=true`):

| Username    | Password       | Can do                                              |
|-------------|----------------|-----------------------------------------------------|
| `operator`  | `operator123`  | View the picture, plan missions, submit them        |
| `commander` | `commander123` | Everything above + approve / reject / activate / abort |
| `admin`     | `admin123`     | Everything above + manage users and roles, read the security audit |

Try it: plan a mission as `operator`, then open a private window (tabs of one window share a session), sign in as `commander`
and approve it; the operator's screen updates live. The demo restricted area *R-1* sits on the
patrol area of hostile target T-03, so critical alerts appear within the first minutes; press
**Replay** in the top bar to watch them again.

## Local development (infrastructure in Docker, apps on the host)

```bash
# PostgreSQL/PostGIS and Redis
docker compose up -d db redis

# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows (PowerShell); on Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head             # create / update the database tables
uvicorn app.main:app --reload

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

No Docker at hand? `BUS_BACKEND=memory PERSISTENCE_ENABLED=false uvicorn app.main:app` runs
everything in memory (no history endpoints).

## Monitoring (optional)

With the backend running (in Docker or by hand), start Prometheus and Grafana:

```bash
docker compose --profile monitoring up -d prometheus grafana
```

Open http://localhost:3000; the dashboard loads by itself and needs no login. To see it under load,
run `python scripts/load_test.py --clients 200` in `backend`.

![Grafana dashboard during a load test](docs/images/monitoring.png)

- The main figure is **delivery latency**: simulator tick to the moment an update is written to a
  client's WebSocket. Tracks from external trackers are left out, because their clocks may differ.
- Both tools are reachable only from your own computer. The production setup neither starts them
  nor serves `/metrics`.
- On Linux, a backend started by hand needs `uvicorn app.main:app --host 0.0.0.0`, so that the
  Prometheus container can reach it.
- Stop them with `docker compose --profile monitoring stop prometheus grafana`.

## Sessions and security audit

- The browser renews its access token in the background; the live picture does not reconnect.
  Lifetimes: `ACCESS_TOKEN_MINUTES`, `SESSION_IDLE_MINUTES`, `SESSION_MAX_HOURS` in `.env.example`.
- Changing a user's role, access or password signs them out everywhere, including open live
  connections.
- Administrators find sign-ins, failed attempts and account changes under the **Audit** tab, or at
  `GET /api/v1/audit`. Entries are deleted after `AUDIT_RETENTION_DAYS` (90).

![Security audit log](docs/images/audit-log.png)

## Public demo deployment

`docker-compose.prod.yml` runs the compiled UI behind Caddy with automatic HTTPS. In demo mode
user management is read-only, visitors' plans are cleared every hour and requests are
rate-limited. Steps: [docs/deployment.md](docs/deployment.md), reasons:
[ADR 0007](docs/adr/0007-public-demo.md).

## Project structure

```text
backend/     FastAPI service (REST + WebSocket), including the scenario simulator
frontend/    React + Vite + Leaflet UI
sdk/python/  c2-client: GeoProjector + sender for external trackers
monitoring/  Prometheus configuration and Grafana dashboard
docs/        ADRs, deployment guide, load test, images
```

## Testing

```bash
cd backend && pytest          # database/Redis tests are skipped when Docker is not running
cd frontend && npm test       # unit tests (Vitest)
cd sdk/python && pytest       # tracker SDK
```

End-to-end tests drive a real browser against the running stack (backend on port 8000 with
Docker services up; the Vite dev server is started automatically if needed):

```bash
cd frontend
npx playwright install chromium   # once
npm run e2e
```

Load test (backend running): `cd backend && python scripts/load_test.py --clients 500`.
Results and the bug it found: [docs/load-test.md](docs/load-test.md).

## Roadmap

The project was built in small, shippable phases. Each phase ended with passing tests;
releases are tagged `v0.5.0` (phases 0 to 4), `v0.6.0` (phase 5) and `v0.7.0` (phase 6).

| Phase | Status | What it delivers |
|-------|--------|------------------|
| 0. Skeleton | Done | Monorepo layout, FastAPI + React/Vite apps, Docker Compose, CI (lint, tests, build) |
| 1. Live map | Done | Track message schema v1, scenario simulator over Ankara, `/ws/live` stream, Leaflet map with affiliation symbols, trails and smooth movement |
| 2. Persistence and events | Done | PostgreSQL/PostGIS with Alembic, Redis Pub/Sub bus, recorder, rule-based event log (new / lost / detected / proximity), spatial queries and track history |
| 3. MVP: users and missions | Done | JWT login with Argon2, roles operator / commander / admin, mission planning on the map, approval workflow with the four-eyes principle, admin panel |
| 4. Replay and area alerts | Done | Restricted areas (geofences) and mission zone alerts, replay of the recorded picture, Playwright end-to-end tests, WebSocket load test (1,000 clients) |
| 5. Real tracker integration | Done | Ingest live tracks from a YOLO + Kalman drone tracker through the versioned message schema, converting image detections to map coordinates |
| 6. Operations and security | Done | Production Docker setup with demo mode, Prometheus metrics and a Grafana dashboard, renewable sessions with immediate sign-out, security audit log |

Design decisions are recorded as [ADRs](docs/adr/).

## License
MIT
