# ADR 0009: Renewable sessions and a security audit log

- Status: accepted (replaces the token part of [ADR 0004](0004-authentication-and-mission-workflow.md))
- Date: 2027-01-02

## Context
A sign-in used to be one access token, valid for 8 hours and kept in `localStorage`. Nothing could
end it early: after an administrator deactivated a user or lowered their role, the old token kept
its old rights until it expired, including for changes (ADR 0004 wrongly said changes were
blocked at once). An open WebSocket outlived even the token. There was also no record of who
signed in, who failed to, or who changed an account.

## Decision
- **Short access token, renewable session.** The access token lives 10 minutes and only in the
  page's memory. An `HttpOnly`, `SameSite=Strict` cookie, sent only to `/api/v1/auth` (and only
  over HTTPS when the site uses it), renews it in the background. A session ends 8 hours after the
  last renewal and at the latest 24 hours after signing in.
- **Rotation with reuse detection.** Every renewal replaces the refresh token. Tokens are signed
  and numbered, so the database stores a number and no token. If a replaced token comes back,
  somebody holds a copy: the session ends and the audit log says so. The previous token stays
  usable for 30 seconds, because two tabs can renew together or an answer can get lost.
- **Ending a session works at once.** Requests are still checked without a database query. Each
  process keeps a small list of ended sessions, only for as long as their access tokens could be
  valid, shared over the message bus and reloaded after a restart. Signing out ends the session;
  changing a user's role, access or password ends all of that user's sessions.
- **The live WebSocket follows the session.** The client sends each renewed token over the open
  connection, so the picture never pauses. The server closes with `4401` when the session ends or
  no renewal arrives in time.
- **Separate security audit log** (`audit_log`, `GET /api/v1/audit`, administrators only):
  sign-ins, failed sign-ins, sign-outs, reused tokens, new users and every change to an account.
  It is not part of the operational event log, which all roles see live. An account change, its
  audit entry and the end of the sessions are one transaction. The API cannot edit or delete
  entries; they are removed after 90 days.
- **Careful with personal data.** A failed sign-in with an unknown username is recorded without the
  typed text, because people sometimes type their password there. In the public demo everybody can
  be an administrator, so network addresses are not recorded and entries are kept for one day.

## Consequences
- One browser has one session: tabs share it, and signing in again replaces it. Use a private
  window to be two users at once.
- A network failure of more than 30 seconds in the middle of a renewal can look like a reused token;
  the user then has to sign in again.
- If Redis loses a message, another backend process may accept an ended session's access token
  until it expires, 10 minutes at most.
- Whoever can write to the database can change the audit log. Protection against that would need
  an append-only store outside the application.
- Login limits are per network address (ADR 0007). Guessing one account from many addresses shows
  up in the audit log but is not blocked.
