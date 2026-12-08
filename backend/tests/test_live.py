import time

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from tests.conftest import auth, fast_settings, token_for


def test_live_socket_sends_snapshot_then_track_updates(client: TestClient) -> None:
    with client.websocket_connect(f"/ws/live?token={token_for()}") as ws:
        snapshot = ws.receive_json()
        assert snapshot["type"] == "snapshot"

        update = ws.receive_json()
        assert update["type"] == "tracks"
        ids = {track["id"] for track in update["tracks"]}
        assert {"uav-01", "unit-01", "tgt-01"} <= ids

        first = update["tracks"][0]
        assert set(first) >= {"lat", "lon", "heading_deg", "speed_mps", "kind", "affiliation"}


def test_tracks_endpoint_returns_latest_state(client: TestClient) -> None:
    deadline = time.monotonic() + 2
    tracks: list[dict] = []
    while not tracks and time.monotonic() < deadline:
        tracks = client.get("/api/v1/tracks").json()
        time.sleep(0.05)

    assert len(tracks) == 10

    one = client.get("/api/v1/tracks/uav-01")
    assert one.status_code == 200
    assert one.json()["callsign"] == "KARTAL-1"


def test_unknown_track_returns_404(client: TestClient) -> None:
    assert client.get("/api/v1/tracks/does-not-exist").status_code == 404


def test_simulator_can_be_disabled() -> None:
    app = create_app(fast_settings(simulator_enabled=False))
    with TestClient(app, headers=auth()) as client:
        time.sleep(0.2)
        assert client.get("/api/v1/tracks").json() == []


def test_events_endpoint_serves_recent_events_without_database(client: TestClient) -> None:
    deadline = time.monotonic() + 2
    events: list[dict] = []
    while not events and time.monotonic() < deadline:
        events = client.get("/api/v1/events").json()
        time.sleep(0.05)

    assert "track_new" in {event["type"] for event in events}


def test_live_socket_rejects_missing_or_bad_token(client: TestClient) -> None:
    for url in ("/ws/live", "/ws/live?token=not-a-jwt"):
        with client.websocket_connect(url) as ws:
            try:
                ws.receive_json()
            except WebSocketDisconnect as exc:
                assert exc.code == 4401
            else:
                raise AssertionError("socket stayed open without a valid token")


def test_rest_endpoints_need_a_token(client: TestClient) -> None:
    assert client.get("/api/v1/tracks", headers={"Authorization": ""}).status_code == 401
    assert client.get("/api/v1/health", headers={"Authorization": ""}).status_code == 200
