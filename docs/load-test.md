# Load test: live WebSocket

`backend/scripts/load_test.py` opens N concurrent clients on `/ws/live` and measures, for every
track update, the delay from the simulator tick (the track's timestamp) to the moment the client
received it: simulator -> Redis -> backend -> WebSocket -> client.

```bash
cd backend
python scripts/load_test.py --clients 500 --duration 30 --ramp 10
```

## Results (2026-12-08)

Setup: one backend process (uvicorn, 1 worker), Redis bus, PostgreSQL recording on, simulator
at 1 Hz with 10 tracks, 4 vCPU Linux container. The load generator ran on the same machine
(one Python process), so part of the latency is the client itself parsing every message.

| Clients | Connected | Errors | Messages/s (total) | Latency p50 | p95 | p99 | max |
|--------:|----------:|-------:|-------------------:|------------:|----:|----:|----:|
| 100     | 100       | 0      | 107                | 10 ms       | 15 ms | 16 ms | 18 ms |
| 250     | 250       | 0      | 272                | 16 ms       | 26 ms | 28 ms | 32 ms |
| 500     | 500       | 0      | 508                | 31 ms       | 58 ms | 65 ms | 69 ms |
| 1,000   | 1,000     | 0      | 1,003              | 54 ms       | 98 ms | 106 ms | 117 ms |

Every client received about one message per second, matching the 1 Hz tick: nothing was dropped.
Redis stayed at 14 client connections throughout.

## What the first run found
Before `LiveHub` (see [ADR 0005](adr/0005-area-rules-replay-and-live-fan-out.md)), each client
opened four Redis subscriptions. With 100 clients only the initial snapshot arrived: the Redis
connection pool (100 connections) was exhausted, the simulator could not publish and the whole
live picture froze. The fix was a single subscription per process with per-client queues.
