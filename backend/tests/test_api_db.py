"""Full application with PostGIS persistence (skipped when the database is not running)."""

import time
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import auth, fast_settings

pytestmark = pytest.mark.db


def wait_for(fetch: Callable[[], Any], timeout_s: float = 3.0) -> Any:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if result := fetch():
            return result
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


def test_simulated_tracks_and_events_are_persisted(clean_db: str) -> None:
    app = create_app(fast_settings(persistence_enabled=True, database_url=clean_db))
    with TestClient(app, headers=auth()) as client:
        events = wait_for(lambda: client.get("/api/v1/events?limit=100").json())
        assert {"track_new"} <= {e["type"] for e in events}

        history = wait_for(
            lambda: (
                (r := client.get("/api/v1/tracks/uav-01/history?minutes=5").json())
                and len(r) >= 3
                and r
            )
        )
        assert history[0]["ts"] <= history[-1]["ts"]

        near = wait_for(
            lambda: client.get(
                "/api/v1/tracks/near", params={"lat": 39.9208, "lon": 32.8541, "radius_m": 3000}
            ).json()
        )
        assert near[0]["track"]["id"] == "unit-01"
        assert near[0]["distance_m"] < 3000


def test_database_endpoints_need_persistence(client: TestClient) -> None:
    response = client.get("/api/v1/tracks/uav-01/history")

    assert response.status_code == 503
