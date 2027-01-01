"""Security audit log: who signed in, who failed to, and who changed which account.

Separate from the operational event log: only administrators read it, and it is never sent over
the live stream. Entries are added inside the transaction of the change they describe, so a
change cannot be stored without its entry. The API has no way to edit or delete entries.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.requests import HTTPConnection

from app.models import AuditRecord
from app.schemas.audit import AuditEntry, AuditType


class Actor(NamedTuple):
    username: str | None
    address: str | None


def request_actor(conn: HTTPConnection, username: str | None) -> Actor:
    """In the public demo every visitor can read the log, so addresses are not recorded."""
    if conn.app.state.settings.demo_mode or conn.client is None:
        return Actor(username, None)
    return Actor(username, conn.client.host)


def add_entry(
    session: AsyncSession,
    kind: AuditType,
    actor: Actor,
    target: str | None = None,
    detail: str | None = None,
) -> None:
    session.add(
        AuditRecord(
            ts=datetime.now(UTC),
            type=kind.value,
            actor=actor.username,
            target=target,
            address=actor.address,
            detail=detail,
        )
    )


async def record_failed_login(db: async_sessionmaker, actor: Actor, account: str | None) -> None:
    """Only names of existing accounts are kept: people sometimes type their password (or an
    e-mail address) into the username field."""
    async with db.begin() as session:
        detail = None if account else "unknown username"
        add_entry(session, AuditType.LOGIN_FAILED, actor, account, detail)


async def list_entries(
    db: async_sessionmaker, types: Sequence[AuditType], before: int | None, limit: int
) -> list[AuditEntry]:
    query = select(AuditRecord).order_by(AuditRecord.id.desc()).limit(limit)
    if types:
        query = query.where(AuditRecord.type.in_([t.value for t in types]))
    if before is not None:
        query = query.where(AuditRecord.id < before)
    async with db() as session:
        records = await session.scalars(query)
        return [AuditEntry.model_validate(r, from_attributes=True) for r in records]
