# ADR 0002: MessageBus abstraction between producers and consumers

- Status: accepted
- Date: 2026-12-08

## Context
Tracks come from several producers over the project's life: the built-in simulator (Phase 1),
external trackers such as the YOLO + Kalman pipeline (Phase 5). Several consumers need every
update: WebSocket clients, the latest-state store, and later persistence and geofence checks.

## Decision
Producers and consumers only talk to a small `MessageBus` protocol (`publish`, `subscribe`).
Phase 1 ships `InMemoryBus` (per-subscriber bounded `asyncio.Queue`, oldest message dropped
when a subscriber is slow). Phase 2 adds a Redis Pub/Sub implementation behind the same protocol.

## Consequences
- A slow browser cannot stall the simulator or other clients.
- Swapping in Redis for multi-process deployment needs no change in producers or consumers.
- The in-memory bus only works inside one process; that is acceptable until Phase 2.
