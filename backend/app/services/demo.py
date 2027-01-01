"""Public demo mode: strangers share the demo accounts, so their changes are limited and
temporary. See ADR 0007."""

import asyncio
import logging
from collections.abc import Callable

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import HTTPConnection

from app.bus import GEOFENCES_TOPIC, MISSIONS_TOPIC, MessageBus
from app.models import EventRecord, GeofenceRecord, MissionRecord, UserRecord
from app.schemas.auth import Principal, Role
from app.schemas.geofence import GeofenceChange
from app.schemas.mission import MissionChange, MissionIn, MissionStatus
from app.services import geofences, missions
from app.services.geofences import DEMO_GEOFENCE

logger = logging.getLogger(__name__)

MAX_MISSIONS = 50
MAX_GEOFENCES = 20

# Waiting for approval, so a visitor can sign in as commander and review it right away.
SAMPLE_MISSION = MissionIn(
    name="Recon north-west (sample)",
    description="Sample plan. Sign in as commander to approve or reject it.",
    asset_track_id="uav-01",
    route=[(39.985, 32.760), (39.985, 32.845), (39.940, 32.845)],
    zone=[(40.010, 32.730), (40.010, 32.870), (39.920, 32.870), (39.920, 32.730)],
)


def forbid_in_demo(conn: HTTPConnection) -> None:
    """Route dependency for changes that would lock other visitors out of the demo."""
    if conn.app.state.settings.demo_mode:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "User management is read-only in the public demo"
        )


def demo_capacity(
    model: type[MissionRecord] | type[GeofenceRecord], maximum: int
) -> Callable[[HTTPConnection], object]:
    """Route dependency: refuse new rows once the shared demo holds ``maximum`` of them."""

    async def check(conn: HTTPConnection) -> None:
        db = conn.app.state.sessionmaker
        if not conn.app.state.settings.demo_mode or db is None:
            return
        async with db() as session:
            count = await session.scalar(select(func.count()).select_from(model))
        if count >= maximum:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "The demo is full; it is cleared automatically soon"
            )

    return check


async def reset_demo(db: async_sessionmaker, bus: MessageBus) -> None:
    """Remove everything visitors created and restore the sample data, live for all users."""
    old_missions = await missions.list_missions(db)
    old_geofences = await geofences.list_geofences(db)
    async with db.begin() as session:
        # Events repeat visitor-written names and notes; alerts of the demo area may stay.
        await session.execute(
            delete(EventRecord).where(
                EventRecord.mission_id.is_not(None)
                | (
                    EventRecord.geofence_id.is_not(None)
                    & ~EventRecord.message.endswith(DEMO_GEOFENCE.name, autoescape=True)
                )
            )
        )
        await session.execute(
            delete(MissionRecord).where(MissionRecord.id.in_([m.id for m in old_missions]))
        )
        await session.execute(
            delete(GeofenceRecord).where(GeofenceRecord.id.in_([g.id for g in old_geofences]))
        )
    for mission in old_missions:
        await bus.publish(MISSIONS_TOPIC, MissionChange(change="delete", mission=mission))
    for geofence in old_geofences:
        await bus.publish(GEOFENCES_TOPIC, GeofenceChange(change="delete", geofence=geofence))

    await geofences.seed_demo_geofence(db)
    for geofence in await geofences.list_geofences(db):
        await bus.publish(GEOFENCES_TOPIC, GeofenceChange(change="upsert", geofence=geofence))
    await _seed_sample_mission(db, bus)


async def _seed_sample_mission(db: async_sessionmaker, bus: MessageBus) -> None:
    async with db() as session:
        author = await session.scalar(select(UserRecord).where(UserRecord.username == "operator"))
    if author is None:
        return
    principal = Principal(
        user_id=author.id,
        username=author.username,
        display_name=author.display_name,
        role=Role(author.role),
    )
    draft = await missions.create_mission(db, SAMPLE_MISSION, principal)
    mission = await missions.set_status(db, draft.id, MissionStatus.PENDING_APPROVAL, None, None)
    await bus.publish(MISSIONS_TOPIC, MissionChange(change="upsert", mission=mission))


async def run_demo_reset(db: async_sessionmaker, bus: MessageBus, interval_s: float) -> None:
    """Reset periodically. The first reset happens at startup (see app.main)."""
    while True:
        await asyncio.sleep(interval_s)
        try:
            await reset_demo(db, bus)
        except Exception:
            logger.exception("Demo reset failed; trying again in %.0f s", interval_s)
