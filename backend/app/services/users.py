import logging
import uuid
from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.security import hash_password, verify_password
from app.models import UserRecord
from app.schemas.audit import AuditType
from app.schemas.auth import Role, UserCreate, UserOut, UserUpdate
from app.services.audit import Actor, add_entry
from app.services.sessions import revoke_all

logger = logging.getLogger(__name__)

# Created on first start in development so the demo can be tried right away.
DEMO_USERS = [
    UserCreate(username="operator", display_name="Operator", password="operator123"),
    UserCreate(
        username="commander", display_name="Commander", password="commander123", role=Role.COMMANDER
    ),
    UserCreate(
        username="admin", display_name="Administrator", password="admin123", role=Role.ADMIN
    ),
]

# Verifying against a real hash even for unknown usernames keeps response times similar,
# so the login endpoint does not reveal which usernames exist.
_DUMMY_HASH = hash_password("timing-equaliser")


class UserExistsError(Exception):
    pass


def to_out(record: UserRecord) -> UserOut:
    return UserOut(
        id=record.id,
        username=record.username,
        display_name=record.display_name,
        role=Role(record.role),
        is_active=record.is_active,
        created_at=record.created_at,
    )


class LoginResult(NamedTuple):
    user: UserOut | None
    # The account that was tried, also when the sign-in failed. None = no such account.
    account: str | None


async def authenticate(db: async_sessionmaker, username: str, password: str) -> LoginResult:
    async with db() as session:
        record = await session.scalar(
            select(UserRecord).where(UserRecord.username == username.lower())
        )
    if record is None:
        verify_password(password, _DUMMY_HASH)
        return LoginResult(None, None)
    if not verify_password(password, record.password_hash) or not record.is_active:
        return LoginResult(None, record.username)
    return LoginResult(to_out(record), record.username)


async def create_user(
    db: async_sessionmaker, data: UserCreate, actor: Actor | None = None
) -> UserOut:
    record = UserRecord(
        id=uuid.uuid4().hex,
        username=data.username.lower(),
        display_name=data.display_name,
        password_hash=hash_password(data.password),
        role=data.role,
        is_active=True,
        created_at=datetime.now(UTC),
    )
    try:
        async with db.begin() as session:
            session.add(record)
            if actor is not None:
                detail = f"role {data.role.value}"
                add_entry(session, AuditType.USER_CREATED, actor, record.username, detail)
    except IntegrityError as exc:
        raise UserExistsError(data.username) from exc
    return to_out(record)


async def list_users(db: async_sessionmaker) -> list[UserOut]:
    async with db() as session:
        records = await session.scalars(select(UserRecord).order_by(UserRecord.username))
        return [to_out(r) for r in records]


async def get_user(db: async_sessionmaker, user_id: str) -> UserOut | None:
    async with db() as session:
        record = await session.get(UserRecord, user_id)
        return to_out(record) if record else None


class UpdateResult(NamedTuple):
    user: UserOut
    revoked_sessions: list[str]


async def update_user(
    db: async_sessionmaker, user_id: str, data: UserUpdate, actor: Actor
) -> UpdateResult | None:
    """Apply the change, its audit entries and the end of the user's sessions together."""
    async with db.begin() as session:
        # Locked, so a sign-in or renewal at the same moment cannot slip past the change.
        record = await session.get(UserRecord, user_id, with_for_update=True)
        if record is None:
            return None
        changes: list[tuple[AuditType, str | None]] = []
        if data.display_name is not None and data.display_name != record.display_name:
            record.display_name = data.display_name
            changes.append((AuditType.USER_RENAMED, f"display name {data.display_name}"))
        ends_sessions = False
        if data.role is not None and data.role != record.role:
            changes.append((AuditType.ROLE_CHANGED, f"{record.role} -> {data.role.value}"))
            record.role = data.role
            ends_sessions = True
        if data.is_active is not None and data.is_active != record.is_active:
            kind = AuditType.USER_ACTIVATED if data.is_active else AuditType.USER_DEACTIVATED
            changes.append((kind, None))
            record.is_active = data.is_active
            ends_sessions = True
        if data.password is not None:
            record.password_hash = hash_password(data.password)
            changes.append((AuditType.PASSWORD_CHANGED, None))
            ends_sessions = True
        for kind, detail in changes:
            add_entry(session, kind, actor, record.username, detail)
        revoked = await revoke_all(session, user_id) if ends_sessions else []
        return UpdateResult(to_out(record), revoked)


async def seed_demo_users(db: async_sessionmaker) -> None:
    async with db() as session:
        count = await session.scalar(select(func.count()).select_from(UserRecord))
    if count:
        return
    for user in DEMO_USERS:
        await create_user(db, user)
    logger.warning("Created demo users (operator, commander, admin). Do not use in production.")
