import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.security import hash_password, verify_password
from app.models import UserRecord
from app.schemas.auth import Principal, Role, UserCreate, UserOut, UserUpdate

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


def to_principal(user: UserOut) -> Principal:
    return Principal(
        user_id=user.id, username=user.username, display_name=user.display_name, role=user.role
    )


async def authenticate(db: async_sessionmaker, username: str, password: str) -> UserOut | None:
    async with db() as session:
        record = await session.scalar(
            select(UserRecord).where(UserRecord.username == username.lower())
        )
    if record is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, record.password_hash) or not record.is_active:
        return None
    return to_out(record)


async def create_user(db: async_sessionmaker, data: UserCreate) -> UserOut:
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


async def update_user(db: async_sessionmaker, user_id: str, data: UserUpdate) -> UserOut | None:
    async with db.begin() as session:
        record = await session.get(UserRecord, user_id)
        if record is None:
            return None
        if data.display_name is not None:
            record.display_name = data.display_name
        if data.role is not None:
            record.role = data.role
        if data.is_active is not None:
            record.is_active = data.is_active
        if data.password is not None:
            record.password_hash = hash_password(data.password)
        return to_out(record)


async def seed_demo_users(db: async_sessionmaker) -> None:
    async with db() as session:
        count = await session.scalar(select(func.count()).select_from(UserRecord))
    if count:
        return
    for user in DEMO_USERS:
        await create_user(db, user)
    logger.warning("Created demo users (operator, commander, admin). Do not use in production.")
