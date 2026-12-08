# ADR 0005: Area rules, replay and live fan-out

- Status: accepted
- Date: 2026-12-08

## Context
Phase 4 adds restricted areas (geofences), alerts when a mission's asset leaves its zone,
playback of the recorded picture, and end-to-end and load tests. The load test exposed a
scaling problem in the live WebSocket.

## Decision
- **Area rules live in their own pure class** (`ZoneMonitor`), next to `EventEngine`. It keeps
  the active geofences and active missions in memory (loaded from PostGIS at startup, then
  kept current from `geofences` and `missions` bus messages), checks each position report
  with a point-in-polygon test and emits `geofence_entered/exited` and
  `mission_zone_exit/return` events.
- **Debounce instead of distance hysteresis**: a crossing counts only after
  `ZONE_CONFIRM_UPDATES` (default 2) consecutive reports on the new side, so a target that
  hovers on a border does not flood the log. Entering is critical for hostile tracks and a
  warning for others.
- **Replay reads the existing position history** (`track_positions`) for a window of at most
  two hours. Points travel as compact arrays `[ts_ms, lat, lon, heading, speed]` and are
  thinned to 2,000 per track, so a two-hour window of the demo stays a few MB. The browser
  interpolates between points and treats gaps over 5 s as "not reported", so dropouts are
  visible in playback too. A mission's replay window is derived from its events.
- **One live hub per backend process** (`LiveHub`). Before, each WebSocket client opened its
  own bus subscriptions (4 Redis connections per client). The load test showed that about
  25 clients exhausted redis-py's connection pool (100); the simulator then blocked on
  `publish` and every client froze. The hub now holds one subscription per topic, serialises
  each message once and copies the text into a bounded queue per client (a slow client drops
  its oldest messages instead of slowing the others).
- Access tokens in `?token=` are masked in server logs (`log_redaction.py`).

## Consequences
- Redis connections no longer grow with the number of viewers (14 with 1,000 clients).
  Horizontal scaling still works: every backend process has its own hub on the shared bus.
- Background jobs that stop unexpectedly are now logged instead of failing silently.
- Area checks run in Python for every report. That is fine for hundreds of tracks; for many
  thousands, a spatial index (e.g. an R-tree or PostGIS `ST_Contains` in batches) would be next.
- Replay is limited to two hours per request and depends on recorded history, so it needs
  persistence enabled.
