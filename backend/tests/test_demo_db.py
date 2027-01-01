"""Public demo mode and production start-up checks (database tests skip without PostGIS)."""

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.main import create_app
from app.models import EventRecord, TrackPosition, TrackRecord
from app.schemas.event import Event, EventType, Severity
from app.schemas.track import Track
from app.services import demo
from app.services.recorder import save_event, save_tracks
from app.services.retention import delete_older_than
from tests.conftest import fast_settings

SAFE = {
    "environment": "production",
    "jwt_secret": "a-real-secret-that-is-long-enough-0123456789",
    "ingest_api_keys": [],
}
SQUARE = [[39.90, 32.80], [39.90, 32.90], [39.96, 32.90], [39.96, 32.80]]


@pytest.mark.parametrize(
    "overrides",
    [
        {"jwt_secret": fast_settings().jwt_secret},
        {"ingest_api_keys": fast_settings().ingest_api_keys},
        {"seed_demo_users": True, "demo_mode": False},
        {"seed_demo_users": True, "demo_mode": True, "persistence_enabled": False},
    ],
    ids=["dev-jwt-secret", "dev-ingest-key", "published-passwords", "demo-without-db"],
)
def test_unsafe_production_settings_are_refused(overrides: dict[str, object]) -> None:
    with pytest.raises(RuntimeError):
        create_app(fast_settings(**(SAFE | overrides)))


@pytest.fixture
def api(clean_db: str) -> Iterator[TestClient]:
    settings = fast_settings(
        **SAFE,
        persistence_enabled=True,
        database_url=clean_db,
        simulator_enabled=False,
        demo_mode=True,
        login_rate_per_minute=5,
    )
    with TestClient(create_app(settings)) as client:
        yield client


def login(api: TestClient, username: str) -> dict[str, str]:
    api.cookies.clear()  # every call is a separate browser
    response = api.post(
        "/api/v1/auth/login", data={"username": username, "password": f"{username}123"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.mark.db
def test_admin_can_look_at_users_but_not_change_them(api: TestClient) -> None:
    admin = login(api, "admin")
    users = api.get("/api/v1/users", headers=admin).json()
    assert len(users) == 3

    victim = next(u for u in users if u["username"] == "commander")
    for change in ({"is_active": False}, {"role": "operator"}, {"password": "hijacked-123"}):
        response = api.patch(f"/api/v1/users/{victim['id']}", headers=admin, json=change)
        assert response.status_code == 403
    created = api.post(
        "/api/v1/users",
        headers=admin,
        json={"username": "mallory", "display_name": "M", "password": "mallory-123"},
    )
    assert created.status_code == 403


@pytest.mark.db
def test_login_attempts_are_limited(api: TestClient) -> None:
    codes = [
        api.post("/api/v1/auth/login", data={"username": "admin", "password": "x"}).status_code
        for _ in range(6)
    ]
    assert codes == [401] * 5 + [429]


@pytest.mark.db
def test_reset_removes_visitor_data_and_restores_samples(api: TestClient) -> None:
    commander = login(api, "commander")
    sample = api.get("/api/v1/missions", headers=commander).json()
    assert [(m["name"], m["status"]) for m in sample] == [
        (demo.SAMPLE_MISSION.name, "pending_approval")
    ]
    assert "approve" in sample[0]["allowed_actions"]

    note = {"note": "visitor text"}
    api.post(f"/api/v1/missions/{sample[0]['id']}/reject", headers=commander, json=note)
    plan = {"name": "Visitor plan", "route": SQUARE[:2]}
    assert api.post("/api/v1/missions", headers=commander, json=plan).status_code == 201
    for fence in api.get("/api/v1/geofences", headers=commander).json():
        api.delete(f"/api/v1/geofences/{fence['id']}", headers=commander)
    area = {"name": "Visitor area", "polygon": SQUARE}
    assert api.post("/api/v1/geofences", headers=commander, json=area).status_code == 201
    for _ in range(50):  # the recorder stores events in the background
        if "visitor text" in api.get("/api/v1/events", headers=commander).text:
            break
        time.sleep(0.05)
    else:
        pytest.fail("the rejection never reached the event log")

    # A visitor's area name also ends up in alerts, even if the area is gone by now.
    state = api.app.state
    alerts = [
        Event(
            ts=datetime.now(UTC),
            type=EventType.GEOFENCE_ENTERED,
            severity=Severity.WARNING,
            message=f"T-03 entered restricted area {name}",
            geofence_id="deleted",
        )
        for name in ("rude words", demo.DEMO_GEOFENCE.name)
    ]
    for alert in alerts:
        api.portal.call(save_event, state.sessionmaker, alert)

    api.portal.call(demo.reset_demo, state.sessionmaker, state.bus)

    missions = api.get("/api/v1/missions", headers=commander).json()
    assert [(m["name"], m["status"]) for m in missions] == [
        (demo.SAMPLE_MISSION.name, "pending_approval")
    ]
    fences = api.get("/api/v1/geofences", headers=commander).json()
    assert [f["name"] for f in fences] == ["R-1 Restricted area (demo)"]
    log = api.get("/api/v1/events", headers=commander).text
    assert "visitor text" not in log
    assert "rude words" not in log
    assert alerts[1].message in log


@pytest.mark.db
def test_demo_stops_accepting_rows_when_full(api: TestClient) -> None:
    commander = login(api, "commander")
    area = {"name": "Visitor area", "polygon": SQUARE}
    codes = [
        api.post("/api/v1/geofences", headers=commander, json=area).status_code
        for _ in range(demo.MAX_GEOFENCES)
    ]
    # The demo area itself counts as one.
    assert codes == [201] * (demo.MAX_GEOFENCES - 1) + [409]


@pytest.mark.db
def test_retention_deletes_only_old_recordings(run_db) -> None:
    now = datetime.now(UTC)

    def track(track_id: str, ts: datetime) -> Track:
        return Track(
            id=track_id,
            kind="uav",
            affiliation="friend",
            callsign=track_id,
            lat=39.9,
            lon=32.8,
            heading_deg=0,
            speed_mps=10,
            timestamp=ts,
            source="simulator",
        )

    async def body(db: async_sessionmaker) -> None:
        old = now - timedelta(hours=8)
        await save_tracks(db, [track("gone", old), track("kept", old)])
        await save_tracks(db, [track("kept", now)])
        for ts in (old, now):
            await save_event(
                db, Event(ts=ts, type=EventType.TRACK_NEW, severity=Severity.INFO, message="x")
            )

        await delete_older_than(db, now - timedelta(hours=6))

        async with db() as session:
            assert (await session.scalars(select(TrackRecord.id))).all() == ["kept"]
            assert await session.scalar(select(func.count()).select_from(TrackPosition)) == 1
            assert await session.scalar(select(func.count()).select_from(EventRecord)) == 1

    run_db(body)
