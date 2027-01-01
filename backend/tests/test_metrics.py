import json
import re
from pathlib import Path

from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.main import create_app
from app.ws.hub import LiveHub
from tests.conftest import auth, fast_settings, token_for

DASHBOARD = (
    Path(__file__).resolve().parents[2] / "monitoring/grafana/dashboards/mission-control.json"
)


def value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_requests_are_labelled_by_route_template_not_by_path(client: TestClient) -> None:
    labels = {"method": "GET", "route": "/tracks/{track_id}", "status": "404"}
    before = value("mcp_http_requests_total", **labels)

    client.get("/api/v1/tracks/secret-id")
    client.get("/wp-admin/probe")

    assert value("mcp_http_requests_total", **labels) == before + 1
    body = client.get("/metrics").text
    assert 'route="unmatched"' in body
    assert "secret-id" not in body
    assert "wp-admin" not in body


def test_live_stream_updates_clients_messages_and_latency(client: TestClient) -> None:
    sent = value("mcp_live_messages_sent_total")
    timed = value("mcp_live_delivery_latency_seconds_count")
    clients = value("mcp_live_clients")

    with client.websocket_connect(f"/ws/live?token={token_for()}") as ws:
        for _ in range(4):
            ws.receive_json()
        assert value("mcp_live_clients") == clients + 1

    assert value("mcp_live_clients") == clients
    assert value("mcp_live_messages_sent_total") >= sent + 3
    assert value("mcp_live_delivery_latency_seconds_count") > timed
    assert value("mcp_tracks", kind="uav") > 0


def test_dropped_messages_are_counted() -> None:
    before = value("mcp_live_messages_dropped_total")
    hub = LiveHub(queue_size=1)
    queue = hub.connect()
    hub.broadcast("old")
    hub.broadcast("new")
    hub.disconnect(queue)
    hub.disconnect(queue)  # a second call must not count the client twice
    assert value("mcp_live_messages_dropped_total") == before + 1


def test_metrics_can_be_switched_off() -> None:
    with TestClient(create_app(fast_settings(metrics_enabled=False)), headers=auth()) as client:
        assert client.get("/metrics").status_code == 404


def test_dashboard_only_uses_metrics_that_exist(client: TestClient) -> None:
    exported = set(re.findall(r"^# TYPE (mcp_\w+)", client.get("/metrics").text, re.MULTILINE))
    dashboard = json.loads(DASHBOARD.read_text("utf-8"))
    queries = " ".join(t["expr"] for p in dashboard["panels"] for t in p.get("targets", []))
    used = {re.sub(r"_bucket$", "", name) for name in re.findall(r"mcp_\w+", queries)}
    assert used
    assert used <= exported
