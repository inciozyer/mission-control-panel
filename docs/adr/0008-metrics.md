# ADR 0008: Metrics with Prometheus and Grafana

- Status: accepted
- Date: 2027-01-02

## Context
The load test measures latency from outside, once. While the system runs, nobody could see how
fast updates reach the clients, how many are connected, or whether messages are being dropped.

## Decision
- **Prometheus pulls, Grafana draws.** The backend only keeps counters in memory and serves them
  on `/metrics`. It works the same when neither tool is running.
- **Latency is measured where it matters:** from the simulator tick to the moment the update is
  written to each client's WebSocket, including the time it waited in that client's queue.
  Network travel to the browser is not included. External trackers have their own clocks, so
  their tracks are not timed.
- **Labels come from small fixed sets** (route template, topic, event type). Track ids, user names
  and source names are never labels: they would create an unlimited number of time series and
  put personal data into the metrics.
- **Optional and local.** Both containers sit behind the Compose profile `monitoring` and listen on
  127.0.0.1. Grafana opens without a login, in read-only mode. `/metrics` has no login either, so
  the production setup switches it off (`METRICS_ENABLED=false`), and CI checks that it stays off.
- **The dashboard is a file in the repository.** A test fails if it uses a metric that the backend
  does not export.

## Consequences
- Several backend processes would each need to be scraped; the dashboard already sums over them.
- Percentiles are estimates within histogram buckets, so they differ slightly from the exact
  values that the load test prints.
- Monitoring the public demo later would need a private route to `/metrics`, for example
  Prometheus inside the same Docker network.
