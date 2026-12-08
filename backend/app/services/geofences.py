import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.geometry import from_geojson, polygon_wkt
from app.models import GeofenceRecord, UserRecord
from app.schemas.geofence import Geofence, GeofenceIn

# A restricted area across the patrol area of hostile track T-03, so the demo shows alerts.
DEMO_GEOFENCE = GeofenceIn(
    name="R-1 Restricted area (demo)",
    polygon=[(39.988, 32.755), (39.988, 32.785), (40.006, 32.785), (40.006, 32.755)],
)


def _query() -> Select:
    return select(
        GeofenceRecord, func.ST_AsGeoJSON(GeofenceRecord.polygon), UserRecord.username
    ).join(UserRecord, GeofenceRecord.created_by_id == UserRecord.id)


def _to_geofence(record: GeofenceRecord, polygon: str, created_by: str) -> Geofence:
    return Geofence(
        id=record.id,
        name=record.name,
        polygon=from_geojson(polygon, polygon=True) or [],
        active=record.active,
        created_by=created_by,
        created_at=record.created_at,
    )


async def list_geofences(db: async_sessionmaker, active_only: bool = False) -> list[Geofence]:
    query = _query().order_by(GeofenceRecord.created_at)
    if active_only:
        query = query.where(GeofenceRecord.active.is_(True))
    async with db() as session:
        return [_to_geofence(*row) for row in (await session.execute(query)).all()]


async def get_geofence(db: async_sessionmaker, geofence_id: str) -> Geofence | None:
    async with db() as session:
        row = (await session.execute(_query().where(GeofenceRecord.id == geofence_id))).first()
    return _to_geofence(*row) if row else None


async def create_geofence(db: async_sessionmaker, data: GeofenceIn, author_id: str) -> Geofence:
    record = GeofenceRecord(
        id=uuid.uuid4().hex,
        name=data.name,
        polygon=polygon_wkt(data.polygon),
        active=data.active,
        created_by_id=author_id,
        created_at=datetime.now(UTC),
    )
    async with db.begin() as session:
        session.add(record)
    geofence = await get_geofence(db, record.id)
    assert geofence is not None
    return geofence


async def set_active(db: async_sessionmaker, geofence_id: str, active: bool) -> Geofence | None:
    async with db.begin() as session:
        record = await session.get(GeofenceRecord, geofence_id)
        if record is None:
            return None
        record.active = active
    return await get_geofence(db, geofence_id)


async def delete_geofence(db: async_sessionmaker, geofence_id: str) -> None:
    async with db.begin() as session:
        record = await session.get(GeofenceRecord, geofence_id)
        if record is not None:
            await session.delete(record)


async def seed_demo_geofence(db: async_sessionmaker) -> None:
    async with db() as session:
        if await session.scalar(select(func.count()).select_from(GeofenceRecord)):
            return
        admin_id = await session.scalar(select(UserRecord.id).where(UserRecord.username == "admin"))
    if admin_id:
        await create_geofence(db, DEMO_GEOFENCE, admin_id)
