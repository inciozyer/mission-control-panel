"""Mission storage in PostGIS. Routes are LINESTRINGs and zones POLYGONs (SRID 4326)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Row, Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from app.db.geometry import from_geojson, line_wkt, polygon_wkt
from app.models import MissionRecord, UserRecord
from app.schemas.auth import Principal
from app.schemas.mission import Mission, MissionIn, MissionStatus

_creator = aliased(UserRecord)
_reviewer = aliased(UserRecord)


def _query() -> Select:
    return (
        select(
            MissionRecord,
            func.ST_AsGeoJSON(MissionRecord.route),
            func.ST_AsGeoJSON(MissionRecord.zone),
            _creator.username,
            _reviewer.username,
        )
        .join(_creator, MissionRecord.created_by_id == _creator.id)
        .outerjoin(_reviewer, MissionRecord.reviewed_by_id == _reviewer.id)
    )


def _to_mission(row: Row) -> Mission:
    record, route, zone, created_by, reviewed_by = row
    return Mission(
        id=record.id,
        name=record.name,
        description=record.description,
        status=MissionStatus(record.status),
        asset_track_id=record.asset_track_id,
        route=from_geojson(route, polygon=False) or [],
        zone=from_geojson(zone, polygon=True),
        created_by=created_by,
        reviewed_by=reviewed_by,
        review_note=record.review_note,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


async def _load(session: AsyncSession, mission_id: str) -> Mission | None:
    row = (await session.execute(_query().where(MissionRecord.id == mission_id))).first()
    return _to_mission(row) if row else None


async def get_mission(db: async_sessionmaker, mission_id: str) -> Mission | None:
    async with db() as session:
        return await _load(session, mission_id)


async def list_missions(
    db: async_sessionmaker, status: MissionStatus | None = None
) -> list[Mission]:
    query = _query().order_by(MissionRecord.updated_at.desc())
    if status:
        query = query.where(MissionRecord.status == status)
    async with db() as session:
        return [_to_mission(row) for row in (await session.execute(query)).all()]


async def create_mission(db: async_sessionmaker, data: MissionIn, author: Principal) -> Mission:
    now = datetime.now(UTC)
    record = MissionRecord(
        id=uuid.uuid4().hex,
        name=data.name,
        description=data.description,
        status=MissionStatus.DRAFT,
        asset_track_id=data.asset_track_id,
        route=line_wkt(data.route),
        zone=polygon_wkt(data.zone) if data.zone else None,
        created_by_id=author.user_id,
        created_at=now,
        updated_at=now,
    )
    async with db.begin() as session:
        session.add(record)
    mission = await get_mission(db, record.id)
    assert mission is not None
    return mission


async def update_mission(db: async_sessionmaker, mission_id: str, data: MissionIn) -> Mission:
    """Replace the plan. Editing a rejected mission sends it back to draft."""
    async with db.begin() as session:
        record = await session.get(MissionRecord, mission_id)
        assert record is not None
        record.name = data.name
        record.description = data.description
        record.asset_track_id = data.asset_track_id
        record.route = line_wkt(data.route)
        record.zone = polygon_wkt(data.zone) if data.zone else None
        record.status = MissionStatus.DRAFT
        record.updated_at = datetime.now(UTC)
    mission = await get_mission(db, mission_id)
    assert mission is not None
    return mission


async def set_status(
    db: async_sessionmaker,
    mission_id: str,
    status: MissionStatus,
    reviewer: Principal | None,
    note: str | None,
) -> Mission:
    async with db.begin() as session:
        record = await session.get(MissionRecord, mission_id)
        assert record is not None
        record.status = status
        record.updated_at = datetime.now(UTC)
        if reviewer is not None:
            record.reviewed_by_id = reviewer.user_id
            record.review_note = note
    mission = await get_mission(db, mission_id)
    assert mission is not None
    return mission


async def delete_mission(db: async_sessionmaker, mission_id: str) -> None:
    async with db.begin() as session:
        record = await session.get(MissionRecord, mission_id)
        if record is not None:
            await session.delete(record)
