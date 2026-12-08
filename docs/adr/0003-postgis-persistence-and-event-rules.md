# ADR 0003: PostGIS persistence and rule-based events

- Status: accepted
- Date: 2026-12-08

## Context
Phase 2 needs durable history (for the event log now, mission replay in Phase 4) and spatial
queries such as "which tracks are within 5 km of this point". Operators also need the raw
stream turned into meaningful events.

## Decision
- **PostgreSQL + PostGIS** with SQLAlchemy 2 (async, asyncpg) and GeoAlchemy2. Points are
  stored as `geometry(Point, 4326)` with GiST indexes; distance queries cast to `geography`
  so radii are in metres. Schema changes go through **Alembic** migrations.
- Three tables: `tracks` (latest state, upserted), `track_positions` (append-only history),
  `events` (event log).
- Persistence is a **bus consumer** (`run_recorder`). A failed write is logged and skipped,
  so a database hiccup never freezes the live picture.
- Events come from an **`EventEngine`** that is pure Python (no I/O) and fully unit tested:
  new / lost / reacquired tracks, UAV detections and hostile proximity alerts. Clearing an
  alert needs 1.2x the trigger distance (hysteresis) so the log does not flicker.

## Consequences
- History and spatial queries are fast and expressive; Phase 4 replay reads `track_positions`.
- One position row per track per tick grows quickly (36k rows/hour with 10 tracks at 1 Hz);
  retention or partitioning by time will be needed for long runs.
- Event state lives in one process; running several backends would need a single event
  worker, which the Redis bus already makes possible.
