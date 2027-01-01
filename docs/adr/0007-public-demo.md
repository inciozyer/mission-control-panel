# ADR 0007: Public demo

- Status: accepted
- Date: 2027-01-01

## Context
People should be able to try the panel from a link, in every role, without installing anything.
The demo accounts have published passwords, including an administrator, so everybody on the
internet can use them. The development setup runs the Vite dev server, has known default
secrets and publishes the database port.

## Decision
- **Separate production setup** (`docker-compose.prod.yml`): Caddy serves the compiled UI,
  obtains the HTTPS certificate and proxies the API and WebSockets. One origin, so no CORS.
  Only Caddy publishes ports. Secrets have no defaults; Compose refuses to start without them.
- **All three demo roles stay usable**, because the roles and the approval workflow are what the
  demo should show. `DEMO_MODE` makes user management **read-only, enforced by the API**, so
  nobody can change a password, lock others out or create accounts.
- **Visitor data is temporary.** Missions and restricted areas (and the events quoting their
  names and notes) are cleared at startup and every hour; the sample area and a sample mission
  waiting for approval come back. The number of missions and areas is capped.
- **Limits per client address** for login attempts (each costs an Argon2 hash) and API calls.
  The address comes from Caddy, which ignores `X-Forwarded-For` values sent by clients.
- **Recordings are deleted after 6 hours.** The simulator writes about 860,000 position rows a
  day, which would fill a small disk.
- **Fail closed.** Outside development the backend refuses to start with the development JWT
  secret or ingest key, or with demo accounts but without demo mode.

## Consequences
- Visitors see each other's missions and areas for up to an hour; the login page says so.
- Rate limits live in the memory of the single backend process. Several instances would need a
  shared counter in Redis.
- There is no account with user-management rights on the demo server.
