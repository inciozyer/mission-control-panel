import time
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from app.schemas.track import Affiliation, Track, TrackKind
from app.services.ingest import namespaced
from tests.conftest import auth, fast_settings

KEY = {"X-API-Key": "dev-ingest-key"}


def detection(track_id: str = "7", lat: float = 39.93) -> dict:
    return {
        "id": track_id,
        "kind": "target",
        "affiliation": "unknown",
        "callsign": f"DRN-{track_id}",
        "lat": lat,
        "lon": 32.86,
        "heading_deg": 90,
        "speed_mps": 4.2,
        "timestamp": datetime.now(UTC).isoformat(),
    }


SENSOR = {
    "id": "cam-1",
    "name": "Drone camera",
    "lat": 39.925,
    "lon": 32.855,
    "alt_m": 120,
    "heading_deg": 45,
    "footprint": [[39.93, 32.85], [39.93, 32.87], [39.94, 32.87], [39.94, 32.85]],
}


@pytest.fixture
def quiet() -> TestClient:
    app = create_app(fast_settings(simulator_enabled=False))
    with TestClient(app, headers=auth()) as client:
        yield client


def test_ids_are_namespaced_by_source() -> None:
    track = Track(
        id="7",
        kind=TrackKind.TARGET,
        affiliation=Affiliation.UNKNOWN,
        callsign="DRN-7",
        lat=39.9,
        lon=32.8,
        heading_deg=0,
        speed_mps=0,
        timestamp=datetime.now(UTC),
    )
    assert namespaced(track, "cam-1").id == "cam-1-7"
    assert namespaced(track, "cam-1").source == "cam-1"
    assert namespaced(namespaced(track, "cam-1"), "cam-1").id == "cam-1-7"


def test_ingested_tracks_reach_live_clients_and_sensor_is_listed(quiet: TestClient) -> None:
    with quiet.websocket_connect(f"/ws/live?token={auth()['Authorization'][7:]}") as live:
        assert live.receive_json()["type"] == "snapshot"
        with quiet.websocket_connect("/ws/ingest", headers=KEY) as ingest:
            ingest.send_json({"source": "cam-1", "sensor": SENSOR, "tracks": [detection()]})
            assert ingest.receive_json() == {"type": "ack", "accepted": 1}

        messages = [live.receive_json(), live.receive_json()]
        by_type = {m["type"]: m for m in messages}
        assert by_type["sensor"]["sensor"]["id"] == "cam-1"
        track = by_type["tracks"]["tracks"][0]
        assert track["id"] == "cam-1-7"
        assert track["source"] == "cam-1"

    assert quiet.get("/api/v1/sensors").json()[0]["name"] == "Drone camera"
    deadline = time.monotonic() + 2
    while quiet.get("/api/v1/tracks/cam-1-7").status_code != 200:
        assert time.monotonic() < deadline
        time.sleep(0.02)


def test_bad_messages_get_an_error_and_the_connection_stays_open(quiet: TestClient) -> None:
    with quiet.websocket_connect("/ws/ingest?key=dev-ingest-key") as ingest:
        ingest.send_text("not json")
        assert ingest.receive_json()["type"] == "error"
        ingest.send_json({"source": "Bad Source!", "tracks": []})
        assert ingest.receive_json()["type"] == "error"
        ingest.send_json({"source": "cam-1", "tracks": [detection(lat=123)]})
        assert ingest.receive_json()["type"] == "error"
        ingest.send_json({"source": "cam-1", "tracks": [detection()]})
        assert ingest.receive_json()["accepted"] == 1


def test_ingest_needs_an_api_key(quiet: TestClient) -> None:
    with quiet.websocket_connect("/ws/ingest") as ws, pytest.raises(WebSocketDisconnect) as exc:
        ws.receive_text()
    assert exc.value.code == 4401
    with (
        quiet.websocket_connect("/ws/ingest", headers={"X-API-Key": "wrong"}) as ws,
        pytest.raises(WebSocketDisconnect),
    ):
        ws.receive_text()

    body = {"source": "cam-1", "tracks": [detection()]}
    assert quiet.post("/api/v1/ingest", json=body).status_code == 401
    assert quiet.post("/api/v1/ingest", json=body, headers=KEY).json() == {
        "type": "ack",
        "accepted": 1,
    }


def test_sensor_list_needs_sign_in() -> None:
    with TestClient(create_app(fast_settings(simulator_enabled=False))) as client:
        assert client.get("/api/v1/sensors").status_code == 401


def test_dev_ingest_key_is_refused_outside_development() -> None:
    with pytest.raises(RuntimeError, match="INGEST_API_KEYS"):
        create_app(fast_settings(environment="production", jwt_secret="x" * 40))


def test_external_tracks_are_forgotten_but_simulated_ones_stay() -> None:
    from datetime import timedelta

    from app.services.track_store import TrackStore

    old = datetime.now(UTC) - timedelta(minutes=10)
    base = {
        "kind": TrackKind.TARGET,
        "affiliation": Affiliation.UNKNOWN,
        "callsign": "X",
        "lat": 39.9,
        "lon": 32.8,
        "heading_deg": 0,
        "speed_mps": 0,
        "timestamp": old,
    }
    store = TrackStore()
    store.upsert_many(
        [
            Track(id="tgt-01", source="simulator", **base),
            Track(id="cam-1-7", source="cam-1", **base),
            Track(id="cam-1-8", source="cam-1", **base | {"timestamp": datetime.now(UTC)}),
        ]
    )

    assert store.prune_external(datetime.now(UTC) - timedelta(minutes=2)) == ["cam-1-7"]
    assert [t.id for t in store.all()] == ["cam-1-8", "tgt-01"]
