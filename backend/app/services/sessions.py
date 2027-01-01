"""Sign-in sessions with rotating refresh tokens. See ADR 0009.

Every renewal replaces the refresh token. If an already replaced one comes back, either the
owner or a thief holds a copy; there is no way to tell which, so the session ends.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.security import RefreshToken, create_access_token, create_refresh_token
from app.models import SessionRecord, UserRecord
from app.schemas.audit import AuditType
from app.schemas.auth import Principal, Role, TokenResponse, UserOut
from app.services.audit import Actor, add_entry

# The previous refresh token still works this long: two tabs may renew at the same moment, or
# the answer may get lost when the page is reloaded.
REUSE_GRACE = timedelta(seconds=30)


class IssuedTokens(NamedTuple):
    response: TokenResponse
    refresh_token: str
    refresh_expires_at: datetime


class SessionEndedError(Exception):
    """The session cannot be renewed. ``revoked`` is set if this attempt ended it."""

    def __init__(self, revoked: str | None = None) -> None:
        super().__init__("Session has ended")
        self.revoked = revoked


def _idle_expiry(created_at: datetime, now: datetime, settings: Settings) -> datetime:
    return min(
        now + timedelta(minutes=settings.session_idle_minutes),
        created_at + timedelta(hours=settings.session_max_hours),
    )


def _issue(
    record: SessionRecord, user: UserRecord, settings: Settings, now: datetime
) -> IssuedTokens:
    principal = Principal(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=Role(user.role),
        session_id=record.id,
    )
    lifetime = min(timedelta(minutes=settings.access_token_minutes), record.expires_at - now)
    access, expires_at = create_access_token(principal, settings.jwt_secret, lifetime, now)
    refresh = create_refresh_token(
        RefreshToken(record.id, record.generation), settings.jwt_secret, record.expires_at
    )
    response = TokenResponse(
        access_token=access,
        expires_at=expires_at,
        expires_in=int(lifetime.total_seconds()),
        user=UserOut.model_validate(user, from_attributes=True),
    )
    return IssuedTokens(response, refresh, record.expires_at)


async def start(
    db: async_sessionmaker, user_id: str, settings: Settings, actor: Actor
) -> IssuedTokens | None:
    """None when the account was deactivated since the password check."""
    now = datetime.now(UTC)
    async with db.begin() as session:
        user = await session.get(UserRecord, user_id, with_for_update={"read": True})
        if user is None or not user.is_active:
            return None
        record = SessionRecord(
            id=uuid.uuid4().hex,
            user_id=user.id,
            generation=0,
            created_at=now,
            renewed_at=now,
            expires_at=_idle_expiry(now, now, settings),
        )
        session.add(record)
        add_entry(session, AuditType.LOGIN_SUCCEEDED, actor, user.username)
        return _issue(record, user, settings, now)


async def renew(
    db: async_sessionmaker, token: RefreshToken, settings: Settings, actor: Actor
) -> IssuedTokens:
    now = datetime.now(UTC)
    async with db.begin() as session:
        # User before session, the same order as in users.update_user, so they cannot deadlock.
        user_id = await session.scalar(
            select(SessionRecord.user_id).where(SessionRecord.id == token.session_id)
        )
        if user_id is None:
            raise SessionEndedError
        user = await session.get(UserRecord, user_id, with_for_update={"read": True})
        record = await session.get(SessionRecord, token.session_id, with_for_update=True)
        if user is None or record is None or not user.is_active:
            raise SessionEndedError
        if record.revoked_at is not None or record.expires_at <= now:
            raise SessionEndedError

        if token.generation == record.generation:
            record.generation += 1
            record.renewed_at = now
            record.expires_at = _idle_expiry(record.created_at, now, settings)
            return _issue(record, user, settings, now)
        if token.generation == record.generation - 1 and now - record.renewed_at <= REUSE_GRACE:
            return _issue(record, user, settings, now)

        record.revoked_at = now
        detail = "an already used refresh token came back; session ended"
        add_entry(
            session, AuditType.SESSION_REUSE, Actor(None, actor.address), user.username, detail
        )
    raise SessionEndedError(revoked=token.session_id)


async def end(
    db: async_sessionmaker, session_id: str, actor: Actor, detail: str | None = None
) -> list[str]:
    """Sign out. Returns the ended session, or nothing if it had already ended."""
    now = datetime.now(UTC)
    async with db.begin() as session:
        record = await session.get(SessionRecord, session_id, with_for_update=True)
        if record is None or record.revoked_at is not None or record.expires_at <= now:
            return []
        record.revoked_at = now
        user = await session.get(UserRecord, record.user_id)
        name = user.username if user else None
        add_entry(session, AuditType.LOGOUT, Actor(name, actor.address), name, detail)
        return [record.id]


async def revoke_all(session: AsyncSession, user_id: str) -> list[str]:
    """End every open session of a user, inside the caller's transaction."""
    now = datetime.now(UTC)
    ended = await session.scalars(
        update(SessionRecord)
        .where(
            SessionRecord.user_id == user_id,
            SessionRecord.revoked_at.is_(None),
            SessionRecord.expires_at > now,
        )
        .values(revoked_at=now)
        .returning(SessionRecord.id)
    )
    return list(ended)


async def delete_expired(db: async_sessionmaker) -> None:
    async with db.begin() as session:
        await session.execute(
            delete(SessionRecord).where(SessionRecord.expires_at < datetime.now(UTC))
        )
