# ADR 0001: Record architecture decisions

- Status: accepted
- Date: 2026-12-08

## Context
The project makes several non-obvious technical choices (map library, message bus, database).
Reviewers should be able to see why each choice was made.

## Decision
Each significant decision is written as a short ADR in `docs/adr/`, numbered in order.

## Consequences
Decisions are easy to review and revisit. Planned next ADRs: Leaflet over OpenLayers,
a `MessageBus` interface with in-memory and Redis implementations, PostGIS for spatial queries.
