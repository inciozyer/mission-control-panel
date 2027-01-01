"""Prometheus metrics of this process, served on ``/metrics``.

Labels only take values from small fixed sets (route templates, topics, event types). Track ids,
user names and source names are never labels: each new value would create a new time series.
"""

import asyncio
import time

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.bus.topics import TOPIC_MODELS
from app.schemas.event import EventType, Severity
from app.schemas.track import TrackKind

LATENCY_BUCKETS = (0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)
# Finer around the 10-150 ms seen in the load test, so the percentiles stay accurate.
DELIVERY_BUCKETS = (0.0025, 0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.25, 0.5, 1, 2.5, 5)

HTTP_REQUESTS = Counter("mcp_http_requests", "REST requests.", ["method", "route", "status"])
HTTP_DURATION = Histogram(
    "mcp_http_request_duration_seconds",
    "Time to answer a REST request.",
    ["method", "route"],
    buckets=LATENCY_BUCKETS,
)

LIVE_CLIENTS = Gauge("mcp_live_clients", "Signed-in clients on /ws/live.")
LIVE_SENT = Counter("mcp_live_messages_sent", "Messages written to /ws/live clients.")
LIVE_DROPPED = Counter(
    "mcp_live_messages_dropped", "Messages skipped because a client read too slowly."
)
LIVE_LATENCY = Histogram(
    "mcp_live_delivery_latency_seconds",
    "Simulator tick to the moment the update is written to one client's WebSocket.",
    buckets=DELIVERY_BUCKETS,
)

BUS_MESSAGES = Counter("mcp_bus_messages", "Messages received from the bus.", ["topic"])
EVENTS = Counter("mcp_events", "Operational events by type.", ["type", "severity"])
TRACKS = Gauge("mcp_tracks", "Tracks in the live picture.", ["kind"])

INGEST_CONNECTIONS = Gauge("mcp_ingest_connections", "External trackers on /ws/ingest.")
INGEST_TRACKS = Counter("mcp_ingest_tracks", "Track updates accepted from external trackers.")

DB_WRITE_DURATION = Histogram(
    "mcp_db_write_duration_seconds",
    "Time the recorder needs for one write, including failed ones.",
    ["kind"],
    buckets=LATENCY_BUCKETS,
)
DB_WRITE_FAILURES = Counter("mcp_db_write_failures", "Recorder writes that failed.", ["kind"])

EVENT_LOOP_LAG = Gauge(
    "mcp_event_loop_lag_seconds", "How late the event loop woke up: rises when it is overloaded."
)

# Create the known series now: dashboards show 0 instead of "No data", and Prometheus sees the
# step from 0 to 1 when something happens for the first time.
for _topic in TOPIC_MODELS:
    BUS_MESSAGES.labels(_topic)
for _type in EventType:
    for _severity in Severity:
        EVENTS.labels(_type.value, _severity.value)
for _kind in TrackKind:
    TRACKS.labels(_kind.value)
for _write in ("tracks", "event"):
    DB_WRITE_DURATION.labels(_write)
    DB_WRITE_FAILURES.labels(_write)

router = APIRouter(include_in_schema=False)


@router.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


async def watch_event_loop(interval_s: float = 1.0) -> None:
    loop = asyncio.get_running_loop()
    while True:
        expected = loop.time() + interval_s
        await asyncio.sleep(interval_s)
        EVENT_LOOP_LAG.set(max(0.0, loop.time() - expected))


class HttpMetricsMiddleware:
    """Counts and times REST requests. Plain ASGI, so WebSockets pass through untouched."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == "/metrics":
            await self.app(scope, receive, send)
            return
        status = 500  # stays 500 when the handler raises before answering
        started = time.perf_counter()

        async def send_and_note_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_note_status)
        finally:
            method, route = _labels(scope)
            HTTP_REQUESTS.labels(method, route, str(status)).inc()
            HTTP_DURATION.labels(method, route).observe(time.perf_counter() - started)


_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def _labels(scope: Scope) -> tuple[str, str]:
    method = scope["method"] if scope["method"] in _METHODS else "other"
    # The router stores the matched route, e.g. /missions/{mission_id}. Real paths contain ids
    # and whatever scanners try, so an unmatched path is never used as a label.
    route = getattr(scope.get("route"), "path", "unmatched")
    # Some FastAPI versions include the router prefix here and some do not.
    return method, route.removeprefix("/api/v1")
