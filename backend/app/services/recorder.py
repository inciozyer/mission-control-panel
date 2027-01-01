"""Bus consumers that write tracks, position history and events to PostGIS."""

import asyncio
import logging

from geoalchemy2 import WKTElement
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bus import EVENTS_TOPIC, TRACKS_TOPIC, MessageBus
from app.core.metrics import DB_WRITE_DURATION, DB_WRITE_FAILURES
from app.models import EventRecord, TrackPosition, TrackRecord
from app.models.track import SRID
from app.schemas.event import Event
from app.schemas.track import Track, TrackBatch

logger = logging.getLogger(__name__)


def to_point(lat: float, lon: float) -> WKTElement:
    # WKT and PostGIS use (x y) = (lon lat) order.
    return WKTElement(f"POINT({lon} {lat})", srid=SRID)


async def save_tracks(sessionmaker: async_sessionmaker, tracks: list[Track]) -> None:
    if not tracks:
        return
    latest = [
        {
            "id": t.id,
            "kind": t.kind,
            "affiliation": t.affiliation,
            "callsign": t.callsign,
            "status": t.status,
            "source": t.source,
            "geom": to_point(t.lat, t.lon),
            "alt_m": t.alt_m,
            "heading_deg": t.heading_deg,
            "speed_mps": t.speed_mps,
            "first_seen_at": t.timestamp,
            "updated_at": t.timestamp,
        }
        for t in tracks
    ]
    upsert = insert(TrackRecord).values(latest)
    upsert = upsert.on_conflict_do_update(
        index_elements=[TrackRecord.id],
        # Everything except first_seen_at follows the newest update.
        set_={
            column: upsert.excluded[column]
            for column in latest[0]
            if column not in ("id", "first_seen_at")
        },
    )
    positions = insert(TrackPosition).values(
        [
            {
                "track_id": t.id,
                "ts": t.timestamp,
                "geom": to_point(t.lat, t.lon),
                "alt_m": t.alt_m,
                "heading_deg": t.heading_deg,
                "speed_mps": t.speed_mps,
            }
            for t in tracks
        ]
    )
    async with sessionmaker.begin() as session:
        await session.execute(upsert)
        await session.execute(positions)


async def save_event(sessionmaker: async_sessionmaker, event: Event) -> None:
    async with sessionmaker.begin() as session:
        session.add(
            EventRecord(
                id=event.id,
                ts=event.ts,
                type=event.type,
                severity=event.severity,
                message=event.message,
                track_id=event.track_id,
                related_track_id=event.related_track_id,
                mission_id=event.mission_id,
                geofence_id=event.geofence_id,
                geom=to_point(event.lat, event.lon) if event.lat is not None else None,
            )
        )


async def run_recorder(bus: MessageBus, sessionmaker: async_sessionmaker) -> None:
    """Persist every track batch and event until cancelled.

    A failed write is logged and skipped, so a short database outage does not stop the
    live picture; the next batch is written as soon as the database is back.
    """

    async def tracks() -> None:
        async for batch in bus.subscribe(TRACKS_TOPIC):
            if isinstance(batch, TrackBatch):
                try:
                    with DB_WRITE_DURATION.labels("tracks").time():
                        await save_tracks(sessionmaker, batch.tracks)
                except Exception:
                    DB_WRITE_FAILURES.labels("tracks").inc()
                    logger.exception("Could not save %d tracks", len(batch.tracks))

    async def events() -> None:
        async for event in bus.subscribe(EVENTS_TOPIC):
            if isinstance(event, Event):
                try:
                    with DB_WRITE_DURATION.labels("event").time():
                        await save_event(sessionmaker, event)
                except Exception:
                    DB_WRITE_FAILURES.labels("event").inc()
                    logger.exception("Could not save event %s", event.id)

    await asyncio.gather(tracks(), events())
