import asyncio
import os
from collections.abc import Awaitable, Callable, Iterator
from datetime import timedelta
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.core.security import DEV_JWT_SECRET, create_access_token
from app.db.session import create_engine, create_sessionmaker
from app.main import create_app
from app.schemas.auth import Principal, Role

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_TEST_DB = "postgresql+asyncpg://mcp:mcp@localhost:5432/mission_control_test"
DEFAULT_TEST_REDIS = "redis://localhost:6379/15"


def fast_settings(**overrides: object) -> Settings:
    """Settings that need no infrastructure and tick fast, so tests run quickly."""
    values: dict[str, object] = {
        "simulator_tick_hz": 20,
        "bus_backend": "memory",
        "persistence_enabled": False,
    }
    return Settings(**(values | overrides))


def token_for(role: Role = Role.OPERATOR, username: str | None = None) -> str:
    """A signed token for tests that do not need a user row in the database."""
    name = username or role.value
    principal = Principal(
        user_id=f"id-{name}",
        username=name,
        display_name=name,
        role=role,
        session_id=f"session-{name}",
    )
    token, _ = create_access_token(principal, DEV_JWT_SECRET, timedelta(minutes=5))
    return token


def auth(role: Role = Role.OPERATOR) -> dict[str, str]:
    return {"Authorization": f"Bearer {token_for(role)}"}


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(fast_settings()), headers=auth()) as test_client:
        yield test_client


# --- PostgreSQL / PostGIS -------------------------------------------------------------


async def _ensure_database(url: str) -> None:
    """Create the test database on first use (needs a running PostgreSQL)."""
    parsed = make_url(url)
    conn = await asyncpg.connect(
        user=parsed.username,
        password=parsed.password,
        host=parsed.host,
        port=parsed.port or 5432,
        database="postgres",
        timeout=3,
    )
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", parsed.database
        )
        if not exists:
            await conn.execute(f'CREATE DATABASE "{parsed.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DB)
    try:
        asyncio.run(_ensure_database(url))
    except (OSError, asyncpg.PostgresError, TimeoutError) as exc:
        pytest.skip(f"PostgreSQL not reachable ({exc.__class__.__name__}); start it with Docker")

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
    return url


DbTest = Callable[[async_sessionmaker], Awaitable[None]]


@pytest.fixture
def run_db(db_url: str) -> Callable[[DbTest], None]:
    """Run an async test body against an empty database."""

    def runner(body: DbTest) -> None:
        async def scenario() -> None:
            engine = create_engine(db_url)
            try:
                async with engine.begin() as conn:
                    await conn.execute(
                        text(
                            "TRUNCATE events, track_positions, tracks, missions, geofences, "
                            "auth_sessions, audit_log, users"
                        )
                    )
                await body(create_sessionmaker(engine))
            finally:
                await engine.dispose()

        asyncio.run(scenario())

    return runner


@pytest.fixture
def clean_db(db_url: str, run_db: Callable[[DbTest], None]) -> str:
    async def nothing(_: async_sessionmaker) -> None:
        return None

    run_db(nothing)
    return db_url


# --- Redis -------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def redis_url() -> str:
    from redis import Redis
    from redis.exceptions import ConnectionError as RedisConnectionError

    url = os.environ.get("TEST_REDIS_URL", DEFAULT_TEST_REDIS)
    try:
        Redis.from_url(url, socket_connect_timeout=2).ping()
    except RedisConnectionError:
        pytest.skip("Redis not reachable; start it with Docker")
    return url
