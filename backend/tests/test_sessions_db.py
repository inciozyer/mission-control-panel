"""Session renewal, revocation and the security audit log (skipped without PostGIS)."""

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from starlette.websockets import WebSocketDisconnect

from app.api.v1.auth import REFRESH_COOKIE
from app.main import create_app
from app.models import AuditRecord, SessionRecord
from app.services.retention import delete_old_audit_entries
from app.services.sessions import REUSE_GRACE, delete_expired
from tests.conftest import fast_settings

pytestmark = pytest.mark.db


def make_app(db_url: str, **overrides: object):
    values = {"persistence_enabled": True, "database_url": db_url, "simulator_enabled": False}
    return create_app(fast_settings(**(values | overrides)))


@pytest.fixture
def api(clean_db: str) -> Iterator[TestClient]:
    with TestClient(make_app(clean_db)) as client:
        yield client


def sign_in(api: TestClient, username: str = "operator") -> dict:
    """Signs in like a new browser; its session cookie stays in the client."""
    api.cookies.clear()
    form = {"username": username, "password": f"{username}123"}
    response = api.post("/api/v1/auth/login", data=form)
    assert response.status_code == 200, response.text
    return response.json()


def bearer(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


def renew_with(api: TestClient, cookie: str):
    api.cookies.clear()
    headers = {"Cookie": f"{REFRESH_COOKIE}={cookie}"}
    return api.post("/api/v1/auth/refresh", headers=headers)


def change_sessions(api: TestClient, **values: object) -> None:
    async def run() -> None:
        async with api.app.state.sessionmaker.begin() as session:
            await session.execute(update(SessionRecord).values(**values))

    api.portal.call(run)


def audit(api: TestClient, admin: dict, query: str = "") -> list[dict]:
    response = api.get(f"/api/v1/audit{query}", headers=bearer(admin))
    assert response.status_code == 200, response.text
    return response.json()


def assert_closed(ws) -> None:
    with pytest.raises(WebSocketDisconnect) as closed:
        while True:
            ws.receive_json()
    assert closed.value.code == 4401


def test_cookie_is_out_of_reach_for_scripts_and_other_sites(api: TestClient) -> None:
    form = {"username": "operator", "password": "operator123"}
    plain = api.post("/api/v1/auth/login", data=form)
    cookie = plain.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/api/v1/auth" in cookie
    assert "secure" not in cookie
    assert plain.cookies[REFRESH_COOKIE] not in plain.text

    encrypted = api.post("https://testserver/api/v1/auth/login", data=form)
    assert "secure" in encrypted.headers["set-cookie"].lower()


def test_renewal_replaces_the_cookie_and_keeps_the_user(api: TestClient) -> None:
    sign_in(api)
    first = api.cookies[REFRESH_COOKIE]

    renewed = api.post("/api/v1/auth/refresh")

    assert renewed.status_code == 200
    assert renewed.json()["user"]["username"] == "operator"
    assert 0 < renewed.json()["expires_in"] <= 600
    assert api.cookies[REFRESH_COOKIE] != first
    assert api.get("/api/v1/tracks", headers=bearer(renewed.json())).status_code == 200


def test_access_and_refresh_tokens_are_not_interchangeable(api: TestClient) -> None:
    session = sign_in(api)
    cookie = api.cookies[REFRESH_COOKIE]

    assert api.get("/api/v1/tracks", headers={"Authorization": f"Bearer {cookie}"}).is_error
    assert renew_with(api, session["access_token"]).status_code == 401
    assert renew_with(api, "").status_code == 401


def test_two_tabs_may_renew_at_the_same_moment(api: TestClient) -> None:
    sign_in(api)
    first = api.cookies[REFRESH_COOKIE]

    one, two = renew_with(api, first), renew_with(api, first)

    assert (one.status_code, two.status_code) == (200, 200)
    # Both tabs end up with a cookie that still works.
    assert renew_with(api, two.cookies[REFRESH_COOKIE]).status_code == 200


def test_a_copied_refresh_token_ends_the_session(api: TestClient) -> None:
    sign_in(api)
    stolen = api.cookies[REFRESH_COOKIE]
    current = renew_with(api, stolen)
    change_sessions(api, renewed_at=datetime.now(UTC) - REUSE_GRACE - timedelta(seconds=1))

    assert renew_with(api, stolen).status_code == 401

    assert renew_with(api, current.cookies[REFRESH_COOKIE]).status_code == 401
    assert api.get("/api/v1/tracks", headers=bearer(current.json())).status_code == 401
    entries = audit(api, sign_in(api, "admin"), "?type=session_reuse")
    assert [(e["target"], e["actor"]) for e in entries] == [("operator", None)]


def test_expired_session_cannot_be_renewed(api: TestClient) -> None:
    sign_in(api)
    change_sessions(api, expires_at=datetime.now(UTC) - timedelta(seconds=1))

    assert api.post("/api/v1/auth/refresh").status_code == 401


def test_renewals_cannot_extend_a_session_past_its_maximum(api: TestClient) -> None:
    sign_in(api)
    change_sessions(api, created_at=datetime.now(UTC) - timedelta(hours=24, seconds=-30))

    assert 0 < api.post("/api/v1/auth/refresh").json()["expires_in"] <= 30


def test_sign_out_stops_tokens_and_live_connection(api: TestClient) -> None:
    session = sign_in(api)
    other = sign_in(api)  # same user in another browser; its cookie is the current one

    with (
        api.websocket_connect(f"/ws/live?token={session['access_token']}") as unaffected,
        api.websocket_connect(f"/ws/live?token={other['access_token']}") as ws,
    ):
        assert ws.receive_json()["type"] == "snapshot"
        cookie = api.cookies[REFRESH_COOKIE]
        assert api.post("/api/v1/auth/logout").status_code == 204
        assert_closed(ws)
        assert unaffected.receive_json()["type"] == "snapshot"

    assert REFRESH_COOKIE not in api.cookies
    assert renew_with(api, cookie).status_code == 401
    assert api.get("/api/v1/tracks", headers=bearer(other)).status_code == 401
    assert api.get("/api/v1/tracks", headers=bearer(session)).status_code == 200


def test_new_sign_in_in_the_same_browser_ends_the_old_session(api: TestClient) -> None:
    old = sign_in(api)
    form = {"username": "commander", "password": "commander123"}
    new = api.post("/api/v1/auth/login", data=form).json()

    assert api.get("/api/v1/tracks", headers=bearer(old)).status_code == 401
    assert api.get("/api/v1/tracks", headers=bearer(new)).status_code == 200


@pytest.mark.parametrize(
    ("change", "entry"),
    [
        ({"role": "commander"}, ("role_changed", "operator -> commander")),
        ({"is_active": False}, ("user_deactivated", None)),
        ({"password": "a-new-password"}, ("password_changed", None)),
    ],
    ids=["role", "access", "password"],
)
def test_account_changes_sign_the_user_out_at_once(
    api: TestClient, change: dict, entry: tuple
) -> None:
    admin = sign_in(api, "admin")
    user = sign_in(api)
    cookie = api.cookies[REFRESH_COOKIE]

    with api.websocket_connect(f"/ws/live?token={user['access_token']}") as ws:
        url = f"/api/v1/users/{user['user']['id']}"
        assert api.patch(url, headers=bearer(admin), json=change).status_code == 200
        assert_closed(ws)

    plan = {"name": "Late plan", "route": [[39.91, 32.81], [39.93, 32.85]]}
    assert api.post("/api/v1/missions", headers=bearer(user), json=plan).status_code == 401
    assert renew_with(api, cookie).status_code == 401
    latest = audit(api, admin)[0]
    assert (latest["type"], latest["detail"]) == entry
    assert (latest["actor"], latest["target"]) == ("admin", "operator")
    assert "a-new-password" not in str(audit(api, admin))


def test_renaming_or_an_unchanged_role_keeps_the_user_signed_in(api: TestClient) -> None:
    admin = sign_in(api, "admin")
    user = sign_in(api)
    change = {"display_name": "Night shift", "role": "operator"}
    api.patch(f"/api/v1/users/{user['user']['id']}", headers=bearer(admin), json=change)

    assert api.post("/api/v1/auth/refresh").json()["user"]["display_name"] == "Night shift"
    assert audit(api, admin)[0]["type"] == "user_renamed"


def test_revocation_survives_a_restart(clean_db: str) -> None:
    with TestClient(make_app(clean_db)) as api:
        session = sign_in(api)
        api.post("/api/v1/auth/logout")
    with TestClient(make_app(clean_db)) as api:
        assert api.get("/api/v1/tracks", headers=bearer(session)).status_code == 401


def test_live_connection_lasts_as_long_as_its_token_is_renewed(clean_db: str) -> None:
    app = make_app(clean_db, access_token_minutes=2 / 60)
    with TestClient(app) as api:
        session = sign_in(api)
        url = f"/ws/live?token={session['access_token']}"
        with api.websocket_connect(url) as renewed, api.websocket_connect(url) as idle:
            time.sleep(1)
            fresh = api.post("/api/v1/auth/refresh").json()["access_token"]
            renewed.send_text("not json")  # ignored
            renewed.send_json({"type": "auth", "token": fresh})
            started = time.monotonic()
            assert_closed(idle)
            assert_closed(renewed)
            assert time.monotonic() - started > 1  # outlived the first token


def test_audit_log_records_sign_ins_without_guessing_names(api: TestClient) -> None:
    for username in ("operator", "my-secret-password"):
        form = {"username": username, "password": "wrong"}
        assert api.post("/api/v1/auth/login", data=form).status_code == 401
    admin = sign_in(api, "admin")

    entries = audit(api, admin)

    assert [(e["type"], e["actor"], e["target"]) for e in entries] == [
        ("login_succeeded", "admin", "admin"),
        ("login_failed", None, None),
        ("login_failed", None, "operator"),
    ]
    assert entries[0]["address"] == "testclient"
    assert "my-secret-password" not in str(entries)
    assert audit(api, admin, f"?before={entries[0]['id']}&limit=1") == [entries[1]]
    assert audit(api, admin, "?type=login_succeeded&type=logout") == [entries[0]]


def test_only_administrators_read_the_audit_log(api: TestClient) -> None:
    commander = sign_in(api, "commander")
    assert api.get("/api/v1/audit", headers=bearer(commander)).status_code == 403
    assert api.get("/api/v1/audit").status_code == 401


def test_public_demo_does_not_record_addresses(clean_db: str) -> None:
    app = make_app(
        clean_db,
        environment="production",
        jwt_secret="a-real-secret-that-is-long-enough-0123456789",
        ingest_api_keys=[],
        demo_mode=True,
    )
    with TestClient(app) as api:
        api.post("/api/v1/auth/login", data={"username": "admin", "password": "x"})
        entries = audit(api, sign_in(api, "admin"))
        assert len(entries) == 2
        assert {e["address"] for e in entries} == {None}


def test_housekeeping_removes_expired_sessions_and_old_entries(api: TestClient) -> None:
    sign_in(api)
    change_sessions(api, expires_at=datetime.now(UTC) - timedelta(seconds=1))
    sign_in(api)
    db = api.app.state.sessionmaker

    async def counts() -> tuple[int, int]:
        async with db() as session:
            return (
                await session.scalar(select(func.count()).select_from(SessionRecord)),
                await session.scalar(select(func.count()).select_from(AuditRecord)),
            )

    api.portal.call(delete_expired, db)
    api.portal.call(delete_old_audit_entries, db, datetime.now(UTC) - timedelta(days=1))
    assert api.portal.call(counts) == (1, 2)
    api.portal.call(delete_old_audit_entries, db, datetime.now(UTC))
    assert api.portal.call(counts) == (1, 0)
