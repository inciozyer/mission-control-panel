"""Shared runtime objects created at startup and stored on ``app.state``.

``HTTPConnection`` is the common base of ``Request`` and ``WebSocket``, so the same
dependency works for REST routes and WebSocket endpoints.
"""

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import HTTPConnection

from app.bus import MessageBus
from app.services.session_guard import SessionGuard
from app.services.track_store import TrackStore
from app.services.track_updater import RecentEvents


def get_bus(conn: HTTPConnection) -> MessageBus:
    return conn.app.state.bus


def get_track_store(conn: HTTPConnection) -> TrackStore:
    return conn.app.state.track_store


def get_session_guard(conn: HTTPConnection) -> SessionGuard:
    return conn.app.state.session_guard


def get_recent_events(conn: HTTPConnection) -> RecentEvents:
    return conn.app.state.recent_events


def get_optional_sessionmaker(conn: HTTPConnection) -> async_sessionmaker | None:
    return conn.app.state.sessionmaker


def get_sessionmaker(conn: HTTPConnection) -> async_sessionmaker:
    sessionmaker = conn.app.state.sessionmaker
    if sessionmaker is None:
        raise HTTPException(status_code=503, detail="Persistence is disabled")
    return sessionmaker
