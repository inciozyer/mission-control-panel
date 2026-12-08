"""Geofences, area alerts and replay through the HTTP API, against PostGIS."""

import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.bus import EVENTS_TOPIC, TRACKS_TOPIC
from app.main import create_app
from app.schemas.event import Event, EventType, Severity
from app.schemas.track import Affiliation, Track, TrackBatch, TrackKind
from tests.conftest import auth, fast_settings
from tests.test_missions_api_db import login

pytestmark = pytest.mark.db

FENCE = [[40.10, 32.60], [40.10, 32.64], [40.12, 32.64], [40.12, 32.60]]


def wait_for(fetch: Callable[[], Any], timeout_s: float = 3.0) -> Any:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if result := fetch():
            return result
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


@pytest.fixture
def api(clean_db: str) -> Iterator[TestClient]:
    app = create_app(
        fast_settings(persistence_enabled=True, database_url=clean_db, simulator_enabled=False)
    )
    with TestClient(app) as client:
        yield client


def hostile_at(lat: float, lon: float) -> TrackBatch:
    track = Track(
        id="tgt-x",
        kind=TrackKind.TARGET,
        affiliation=Affiliation.HOSTILE,
        callsign="T-X",
        lat=lat,
        lon=lon,
        heading_deg=0,
        speed_mps=5,
        timestamp=datetime.now(UTC),
    )
    return TrackBatch(tracks=[track])


def test_demo_geofence_is_seeded_and_only_commanders_manage_fences(api: TestClient) -> None:
    operator = login(api, "operator", "operator123")
    commander = login(api, "commander", "commander123")

    fences = api.get("/api/v1/geofences", headers=operator).json()
    assert [f["name"] for f in fences] == ["R-1 Restricted area (demo)"]

    body = {"name": "No-fly B", "polygon": FENCE}
    assert api.post("/api/v1/geofences", headers=operator, json=body).status_code == 403
    created = api.post("/api/v1/geofences", headers=commander, json=body)
    assert created.status_code == 201, created.text
    fence = created.json()
    assert fence["created_by"] == "commander"
    assert fence["active"] is True
    assert len(fence["polygon"]) == 4

    fid = fence["id"]
    assert (
        api.patch(f"/api/v1/geofences/{fid}", headers=operator, json={"active": False}).status_code
        == 403
    )
    off = api.patch(f"/api/v1/geofences/{fid}", headers=commander, json={"active": False})
    assert off.json()["active"] is False
    assert api.delete(f"/api/v1/geofences/{fid}", headers=commander).status_code == 204
    assert api.delete(f"/api/v1/geofences/{fid}", headers=commander).status_code == 404

    too_small = api.post(
        "/api/v1/geofences", headers=commander, json={"name": "x", "polygon": FENCE[:2]}
    )
    assert too_small.status_code == 422


def test_track_entering_a_new_geofence_raises_a_critical_event(api: TestClient) -> None:
    commander = login(api, "commander", "commander123")
    with api.websocket_connect(f"/ws/live?token={commander['Authorization'][7:]}") as ws:
        ws.receive_json()  # snapshot
        api.post(
            "/api/v1/geofences", headers=commander, json={"name": "No-fly B", "polygon": FENCE}
        )
        message = ws.receive_json()
        assert message["type"] == "geofence"
        assert message["change"] == "upsert"

    bus = api.app.state.bus
    for lat in (40.05, 40.11, 40.11):
        api.portal.call(bus.publish, TRACKS_TOPIC, hostile_at(lat, 32.62))

    events = wait_for(
        lambda: [
            e
            for e in api.get("/api/v1/events", headers=commander).json()
            if e["type"] == "geofence_entered"
        ]
    )
    assert events[0]["severity"] == "critical"
    assert events[0]["track_id"] == "tgt-x"
    assert events[0]["geofence_id"]


def test_events_can_be_filtered_by_mission(api: TestClient) -> None:
    headers = login(api, "operator", "operator123")
    bus = api.app.state.bus
    for mission_id in ("m-1", "m-2", None):
        event = Event(
            ts=datetime.now(UTC),
            type=EventType.MISSION_ACTIVATED,
            severity=Severity.INFO,
            message="x",
            mission_id=mission_id,
        )
        api.portal.call(bus.publish, EVENTS_TOPIC, event)

    wait_for(lambda: len(api.get("/api/v1/events", headers=headers).json()) == 3)
    only = api.get("/api/v1/events", headers=headers, params={"mission_id": "m-1"}).json()

    assert [e["mission_id"] for e in only] == ["m-1"]


def test_replay_returns_recorded_tracks_and_events(clean_db: str) -> None:
    app = create_app(fast_settings(persistence_enabled=True, database_url=clean_db))
    with TestClient(app, headers=auth()) as client:
        wait_for(lambda: len(client.get("/api/v1/tracks/uav-01/history?minutes=5").json()) >= 5)
        replay = client.get("/api/v1/replay").json()

        tracks = {t["id"]: t for t in replay["tracks"]}
        assert {"uav-01", "unit-01", "tgt-01"} <= set(tracks)
        points = tracks["uav-01"]["points"]
        assert len(points) >= 5
        assert all(len(p) == 5 for p in points)
        assert points == sorted(points)
        assert tracks["tgt-01"]["affiliation"] == "hostile"
        assert "track_new" in {e["type"] for e in replay["events"]}
        times = [e["ts"] for e in replay["events"]]
        assert times == sorted(times)

        end = datetime.now(UTC)
        too_long = {"start": (end - timedelta(hours=3)).isoformat(), "end": end.isoformat()}
        assert client.get("/api/v1/replay", params=too_long).status_code == 422
        backwards = {"start": end.isoformat(), "end": (end - timedelta(minutes=1)).isoformat()}
        assert client.get("/api/v1/replay", params=backwards).status_code == 422
        old = {
            "start": (end - timedelta(days=2)).isoformat(),
            "end": (end - timedelta(days=2) + timedelta(minutes=5)).isoformat(),
        }
        assert client.get("/api/v1/replay", params=old).json()["tracks"] == []


def test_replay_needs_persistence(client: TestClient) -> None:
    assert client.get("/api/v1/replay").status_code == 503
