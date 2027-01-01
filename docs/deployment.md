# Deploying the public demo

`docker-compose.prod.yml` runs the whole system on one Linux server:

```mermaid
flowchart LR
    V[Visitor's browser] -- "HTTPS + WSS, ports 80/443" --> W[web: Caddy<br/>compiled UI, certificate]
    subgraph Server["Private Docker network"]
        W -- "/api, /ws, /docs" --> B[backend: FastAPI]
        B --> P[(PostgreSQL + PostGIS)]
        B <--> R[(Redis)]
    end
```

Only `web` is reachable from outside. What visitors may do, and why, is in
[ADR 0007](adr/0007-public-demo.md).

## Requirements

- An **x86-64** Linux server with at least 2 GB of memory and Docker. The running stack uses
  about 200 MB; building the images needs the rest. This setup was tested on
  x86-64; on an ARM server, first check that the PostGIS image offers an ARM build.
- A domain or subdomain whose DNS **A record** points to the server.
- Inbound TCP ports 80 and 443 open (UDP 443 is optional, for HTTP/3).

## Try the production build on your own computer

Stop the development stack first if it uses the same ports.

```bash
cp .env.prod.example .env.prod    # fill in POSTGRES_PASSWORD and JWT_SECRET
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

Open http://localhost. With `SITE_ADDRESS=:80` there is no HTTPS, so never expose it like this.

## On the server

```bash
git clone https://github.com/inciozyer/mission-control-panel.git
cd mission-control-panel
cp .env.prod.example .env.prod
nano .env.prod                    # SITE_ADDRESS=your.domain and the two secrets
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

Caddy requests the certificate on the first start; the DNS record must already be in place.
Containers restart by themselves after a reboot.

| Task | Command (add `-f docker-compose.prod.yml --env-file .env.prod` after `docker compose`) |
|------|---------|
| Status | `docker compose ps` |
| Logs | `docker compose logs -f backend web` |
| Update | `git pull`, then `docker compose up -d --build` |
| Stop | `docker compose down` (the database is kept) |
| Start over with an empty database | `docker compose down -v` |

## Settings

| Variable | Default | Meaning |
|----------|---------|---------|
| `SITE_ADDRESS` | `:80` | Domain of the demo; a domain switches HTTPS on |
| `POSTGRES_PASSWORD`, `JWT_SECRET` | none, required | Random secrets |
| `INGEST_API_KEYS` | `[]` | Keys for external trackers; empty = nobody can send tracks |
| `DEMO_RESET_MINUTES` | `60` | How often visitors' missions and areas are cleared |
| `HISTORY_RETENTION_HOURS` | `6` | Age at which recorded positions and events are deleted |
| `AUDIT_RETENTION_DAYS` | `1` | Age at which security audit entries are deleted |
| `LOGIN_RATE_PER_MINUTE` | `10` | Login attempts per address |
| `API_RATE_PER_MINUTE` | `300` | API requests per address |

The map uses the public OpenStreetMap tiles, which is fine for a small demo. For more traffic,
choose another provider (see `frontend/src/features/map/basemap.ts`).
