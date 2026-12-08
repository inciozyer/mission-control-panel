"""Read-side queries against PostGIS."""

import math
from datetime import datetime

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models import EventRecord, TrackPosition, TrackRecord
from app.models.track import SRID
from app.schemas.event import Event
from app.schemas.history import NearbyTrack, TrackPoint
from app.schemas.replay import Replay, ReplayPoint, ReplayTrack
from app.schemas.track import Track


async def list_events(
    sessionmaker: async_sessionmaker,
    limit: int,
    track_id: str | None = None,
    before: datetime | None = None,
    mission_id: str | None = None,
    since: datetime | None = None,
    oldest_first: bool = False,
    inclusive: bool = False,
) -> list[Event]:
    order = EventRecord.ts.asc() if oldest_first else EventRecord.ts.desc()
    query = select(EventRecord, func.ST_Y(EventRecord.geom), func.ST_X(EventRecord.geom)).order_by(
        order
    )
    if mission_id:
        query = query.where(EventRecord.mission_id == mission_id)
    if since:
        query = query.where(EventRecord.ts >= since)
    if track_id:
        query = query.where(
            (EventRecord.track_id == track_id) | (EventRecord.related_track_id == track_id)
        )
    if before:
        query = query.where(EventRecord.ts <= before if inclusive else EventRecord.ts < before)
    async with sessionmaker() as session:
        rows = (await session.execute(query.limit(limit))).all()
    return [
        Event(
            id=record.id,
            ts=record.ts,
            type=record.type,
            severity=record.severity,
            message=record.message,
            track_id=record.track_id,
            related_track_id=record.related_track_id,
            mission_id=record.mission_id,
            geofence_id=record.geofence_id,
            lat=lat,
            lon=lon,
        )
        for record, lat, lon in rows
    ]


async def track_history(
    sessionmaker: async_sessionmaker, track_id: str, since: datetime
) -> list[TrackPoint]:
    query = (
        select(
            TrackPosition.ts,
            func.ST_Y(TrackPosition.geom),
            func.ST_X(TrackPosition.geom),
            TrackPosition.alt_m,
            TrackPosition.heading_deg,
            TrackPosition.speed_mps,
        )
        .where(TrackPosition.track_id == track_id, TrackPosition.ts >= since)
        .order_by(TrackPosition.ts)
    )
    async with sessionmaker() as session:
        rows = (await session.execute(query)).all()
    return [
        TrackPoint(ts=ts, lat=lat, lon=lon, alt_m=alt, heading_deg=hdg, speed_mps=spd)
        for ts, lat, lon, alt, hdg, spd in rows
    ]


async def tracks_near(
    sessionmaker: async_sessionmaker, lat: float, lon: float, radius_m: float
) -> list[NearbyTrack]:
    """Tracks within ``radius_m`` metres, nearest first (geography = metres on the ellipsoid)."""
    center = cast(func.ST_SetSRID(func.ST_MakePoint(lon, lat), SRID), Geography)
    here = cast(TrackRecord.geom, Geography)
    distance = func.ST_Distance(here, center).label("distance_m")
    query = (
        select(TrackRecord, func.ST_Y(TrackRecord.geom), func.ST_X(TrackRecord.geom), distance)
        .where(func.ST_DWithin(here, center, radius_m))
        .order_by(distance)
    )
    async with sessionmaker() as session:
        rows = (await session.execute(query)).all()
    return [
        NearbyTrack(
            track=Track(
                id=r.id,
                kind=r.kind,
                affiliation=r.affiliation,
                callsign=r.callsign,
                lat=lat_,
                lon=lon_,
                alt_m=r.alt_m,
                heading_deg=r.heading_deg,
                speed_mps=r.speed_mps,
                status=r.status,
                source=r.source,
                timestamp=r.updated_at,
            ),
            distance_m=round(dist, 1),
        )
        for r, lat_, lon_, dist in rows
    ]


def _thin(points: list[ReplayPoint], max_points: int) -> list[ReplayPoint]:
    """Keep every k-th point (and always the last one) so long windows stay light."""
    if len(points) <= max_points:
        return points
    step = math.ceil(len(points) / max_points)
    kept = points[::step]
    if kept[-1] is not points[-1]:
        kept.append(points[-1])
    return kept


async def replay(
    sessionmaker: async_sessionmaker,
    start: datetime,
    end: datetime,
    max_points_per_track: int = 2_000,
    max_events: int = 2_000,
) -> Replay:
    """Everything needed to play back the picture between ``start`` and ``end``."""
    positions = (
        select(
            TrackPosition.track_id,
            TrackPosition.ts,
            func.ST_Y(TrackPosition.geom),
            func.ST_X(TrackPosition.geom),
            TrackPosition.heading_deg,
            TrackPosition.speed_mps,
        )
        .where(TrackPosition.ts >= start, TrackPosition.ts <= end)
        .order_by(TrackPosition.track_id, TrackPosition.ts)
    )
    async with sessionmaker() as session:
        rows = (await session.execute(positions)).all()
        ids = {row[0] for row in rows}
        records = (
            (await session.execute(select(TrackRecord).where(TrackRecord.id.in_(ids))))
            .scalars()
            .all()
        )
    by_track: dict[str, list[ReplayPoint]] = {}
    for track_id, ts, lat, lon, heading, speed in rows:
        by_track.setdefault(track_id, []).append(
            (int(ts.timestamp() * 1000), round(lat, 6), round(lon, 6), heading, speed)
        )
    tracks = [
        ReplayTrack(
            id=r.id,
            kind=r.kind,
            affiliation=r.affiliation,
            callsign=r.callsign,
            points=_thin(by_track[r.id], max_points_per_track),
        )
        for r in sorted(records, key=lambda r: r.id)
    ]
    events = await list_events(
        sessionmaker, max_events, since=start, before=end, oldest_first=True, inclusive=True
    )
    return Replay(start=start, end=end, tracks=tracks, events=events)
