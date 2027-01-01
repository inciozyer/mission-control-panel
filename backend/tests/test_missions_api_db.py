"""Auth, users and missions through the HTTP API, against PostGIS (skipped without it)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import fast_settings

pytestmark = pytest.mark.db

ROUTE = [[39.91, 32.81], [39.93, 32.85], [39.95, 32.89]]
ZONE = [[39.90, 32.80], [39.90, 32.90], [39.96, 32.90], [39.96, 32.80]]


@pytest.fixture
def api(clean_db: str) -> Iterator[TestClient]:
    app = create_app(
        fast_settings(persistence_enabled=True, database_url=clean_db, simulator_enabled=False)
    )
    with TestClient(app) as client:
        yield client


def login(api: TestClient, username: str, password: str) -> dict[str, str]:
    api.cookies.clear()  # every call is a separate browser
    response = api.post("/api/v1/auth/login", data={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_login_with_demo_users_and_wrong_password(api: TestClient) -> None:
    headers = login(api, "commander", "commander123")

    me = api.get("/api/v1/auth/me", headers=headers).json()
    assert me["role"] == "commander"
    bad = api.post("/api/v1/auth/login", data={"username": "commander", "password": "nope"})
    assert bad.status_code == 401
    unknown = api.post("/api/v1/auth/login", data={"username": "ghost", "password": "x"})
    assert unknown.status_code == 401


def test_admin_manages_users_and_others_cannot(api: TestClient) -> None:
    admin = login(api, "admin", "admin123")
    operator = login(api, "operator", "operator123")

    assert api.get("/api/v1/users", headers=operator).status_code == 403
    created = api.post(
        "/api/v1/users",
        headers=admin,
        json={"username": "pilot", "display_name": "Pilot", "password": "pilot-pass-1"},
    )
    assert created.status_code == 201
    user_id = created.json()["id"]
    duplicate = api.post(
        "/api/v1/users",
        headers=admin,
        json={"username": "pilot", "display_name": "P", "password": "pilot-pass-1"},
    )
    assert duplicate.status_code == 409

    login(api, "pilot", "pilot-pass-1")
    api.patch(f"/api/v1/users/{user_id}", headers=admin, json={"is_active": False})
    blocked = api.post("/api/v1/auth/login", data={"username": "pilot", "password": "pilot-pass-1"})
    assert blocked.status_code == 401

    me = api.get("/api/v1/auth/me", headers=admin).json()
    self_demote = api.patch(f"/api/v1/users/{me['id']}", headers=admin, json={"role": "operator"})
    assert self_demote.status_code == 409


def test_mission_workflow_with_four_eyes_and_events(api: TestClient) -> None:
    operator = login(api, "operator", "operator123")
    commander = login(api, "commander", "commander123")
    plan = {"name": "Recon Cankaya", "asset_track_id": "uav-01", "route": ROUTE, "zone": ZONE}

    created = api.post("/api/v1/missions", headers=operator, json=plan)
    assert created.status_code == 201, created.text
    mission = created.json()
    mid = mission["id"]
    assert mission["status"] == "draft"
    assert mission["route"] == ROUTE
    assert mission["zone"] == ZONE
    assert mission["allowed_actions"] == ["submit"]
    assert mission["route_length_m"] > 0

    assert api.post(f"/api/v1/missions/{mid}/approve", headers=commander).status_code == 409
    assert api.post(f"/api/v1/missions/{mid}/submit", headers=operator).status_code == 200
    assert api.post(f"/api/v1/missions/{mid}/approve", headers=operator).status_code == 403
    reject = api.post(f"/api/v1/missions/{mid}/reject", headers=commander, json={})
    assert reject.status_code == 422

    rejected = api.post(
        f"/api/v1/missions/{mid}/reject", headers=commander, json={"note": "Avoid the city"}
    ).json()
    assert rejected["status"] == "rejected"
    assert rejected["reviewed_by"] == "commander"

    edited = api.put(f"/api/v1/missions/{mid}", headers=operator, json=plan | {"name": "Recon 2"})
    assert edited.json()["status"] == "draft"
    api.post(f"/api/v1/missions/{mid}/submit", headers=operator)
    approved = api.post(f"/api/v1/missions/{mid}/approve", headers=commander).json()
    assert approved["status"] == "approved"
    assert approved["allowed_actions"] == ["activate", "abort"]

    events = api.get("/api/v1/events?limit=20", headers=operator).json()
    mission_events = [e["type"] for e in events if e["mission_id"] == mid]
    assert "mission_approved" in mission_events
    assert "mission_rejected" in mission_events


def test_invalid_plans_are_rejected(api: TestClient) -> None:
    operator = login(api, "operator", "operator123")

    outside = api.post(
        "/api/v1/missions",
        headers=operator,
        json={"name": "Out", "route": [[39.91, 32.81], [40.5, 33.5]], "zone": ZONE},
    )
    too_short = api.post("/api/v1/missions", headers=operator, json={"name": "X", "route": ROUTE})

    assert outside.status_code == 422
    assert too_short.status_code == 422
    assert api.get("/api/v1/missions", headers={}).status_code == 401
