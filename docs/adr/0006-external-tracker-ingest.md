# ADR 0006: External tracker ingest

- Status: accepted
- Date: 2026-12-09

## Context
The panel must show tracks from a real sensor pipeline: a YOLO + Kalman tracker that runs on
drone video. That tracker knows pixels and track ids; the panel knows latitude/longitude and
Track schema v1. Sensor software is usually written and deployed separately from the C2 system.

## Decision
- **One ingest endpoint, same schema.** `/ws/ingest` (and `POST /api/v1/ingest` for simple
  clients) accepts `IngestBatch` = source + optional sensor state + Track v1 list. Tracks are
  published on the same bus topic as the simulator, so event rules, geofences, recording and
  replay work for real tracks with no changes.
- **Machines use API keys, people use JWT.** Keys come from `INGEST_API_KEYS`, are compared in
  constant time and the development key is refused outside development.
- **Ids are namespaced by source** on the server (`cam-1-7`), so two cameras cannot overwrite
  each other or the simulator.
- **Projection happens at the edge**, in a small client SDK (`sdk/python/c2_client`), because
  only the sensor knows its pose. `GeoProjector` intersects the pixel ray with flat ground;
  `TrackMapper` uses the bottom centre of each box and estimates heading/speed from smoothed
  ground movement.
- **Never block the video loop.** The client sends from a background thread through a small
  queue that drops the oldest batch when the panel is unreachable, and reconnects with backoff.
- **Each batch is acknowledged** (`ack` / `error`), so a schema mismatch shows up in the
  tracker's log instead of silently disappearing.
- Sensor state (position, ground footprint) is broadcast so operators see what the camera covers.
- Camera tracks are forgotten 120 s after their last update; a tracker creates a new id for
  every object it sees and they would pile up otherwise.

## Consequences
- Any tracker can be integrated by sending JSON; the SDK is a convenience, not a requirement.
- Flat-ground projection is wrong on hills and at shallow angles; a DEM and a calibrated camera
  model (distortion, roll) are the next steps for accuracy. Telemetry from the drone (MAVLink)
  could replace the fixed pose.
- Static API keys have no expiry; per-sensor keys with rotation, or mTLS, would be the
  production answer.
