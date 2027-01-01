# ADR 0004: Authentication, roles and the mission approval workflow

- Status: accepted; the token lifetime and storage described here were replaced by
  [ADR 0009](0009-sessions-and-security-audit.md)
- Date: 2026-12-08

## Context
A C2 tool must know who is acting and limit what each person can do. Missions planned by
operators need a commander's approval before they run.

## Decision
- **Stateless JWT access tokens** (HS256, 8 h) issued by `POST /api/v1/auth/login`
  (OAuth2 password form, so Swagger's *Authorize* button works). Passwords are hashed with
  **Argon2** (`pwdlib`). Login takes the same time for unknown users to avoid username probing.
- **Three ordered roles**: operator < commander < admin. A route declares the minimum role.
- Read endpoints and the WebSocket only verify the token signature (no DB hit per message).
  The WebSocket takes the token as `?token=` because browsers cannot set headers on it, and
  closes with code `4401` on a bad token so the UI can sign out instead of retrying.
- **Mission workflow as a pure rule table** (`mission_rules.py`): allowed transitions, minimum
  role, author-only edits, a mandatory reason for rejection and the **four-eyes principle**
  (nobody approves their own mission). The API returns `allowed_actions` per mission so the UI
  never re-implements the policy. Every transition is published as an event (audit trail).
- Routes and zones are stored as PostGIS `LINESTRING` / `POLYGON`; the API checks that every
  waypoint lies inside the zone.

## Consequences
- Deactivating a user blocks new logins and every mutating call at once, but an already issued
  token keeps read access until it expires (max 8 h). Refresh tokens or a deny-list would close
  that gap.
- The token is kept in `localStorage` for simplicity; an httpOnly cookie would protect it from
  injected scripts at the cost of CSRF handling.
- A token in the WebSocket URL can appear in proxy logs; a first-message handshake would avoid it.
- Outside `ENVIRONMENT=development` the app refuses to start with the default JWT secret.
