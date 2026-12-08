"""Integration tests against a real PostGIS database (skipped when it is not running)."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.geo import destination
from app.models import TrackPosition, TrackRecord
from app.schemas.event import Event, EventType, Severity
from app.schemas.track import Affiliation, Track, TrackKind
from app.services import queries
from app.services.recorder import save_event, save_tracks

pytestmark = pytest.mark.db

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
CENTER = (39.92, 32.85)


def track(id_: str, metres_east: float, ts: datetime = T0) -> Track:
    lat, lon = destination(*CENTER, 90, metres_east)
    return Track(
        id=id_,
        kind=TrackKind.UAV,
        affiliation=Affiliation.FRIEND,
        callsign=id_.upper(),
        lat=lat,
        lon=lon,
        heading_deg=90,
        speed_mps=30,
        timestamp=ts,
    )


def test_tracks_are_upserted_and_history_is_appended(run_db: Callable) -> None:
    async def body(db: async_sessionmaker) -> None:
        await save_tracks(db, [track("a", 0)])
        await save_tracks(db, [track("a", 300, T0 + timedelta(seconds=10))])

        async with db() as session:
            record = (await session.execute(select(TrackRecord))).scalar_one()
            positions = await session.scalar(select(func.count()).select_from(TrackPosition))
        assert record.first_seen_at == T0
        assert record.updated_at == T0 + timedelta(seconds=10)
        assert positions == 2

        history = await queries.track_history(db, "a", since=T0)
        assert [p.ts for p in history] == [T0, T0 + timedelta(seconds=10)]
        assert history[1].lon > history[0].lon

    run_db(body)


def test_tracks_near_uses_metres_and_sorts_by_distance(run_db: Callable) -> None:
    async def body(db: async_sessionmaker) -> None:
        await save_tracks(db, [track("far", 4_000), track("near", 500), track("out", 9_000)])

        nearby = await queries.tracks_near(db, *CENTER, radius_m=5_000)

        assert [n.track.id for n in nearby] == ["near", "far"]
        assert nearby[0].distance_m == pytest.approx(500, rel=0.01)

    run_db(body)


def test_events_are_listed_newest_first_and_filtered_by_track(run_db: Callable) -> None:
    async def body(db: async_sessionmaker) -> None:
        for i, track_id in enumerate(["a", "b", "a"]):
            await save_event(
                db,
                Event(
                    ts=T0 + timedelta(seconds=i),
                    type=EventType.TRACK_NEW,
                    severity=Severity.INFO,
                    message=f"event {i}",
                    track_id=track_id,
                    lat=CENTER[0],
                    lon=CENTER[1],
                ),
            )

        newest = await queries.list_events(db, limit=2)
        for_a = await queries.list_events(db, limit=10, track_id="a")
        older = await queries.list_events(db, limit=10, before=T0 + timedelta(seconds=1))

        assert [e.message for e in newest] == ["event 2", "event 1"]
        assert [e.message for e in for_a] == ["event 2", "event 0"]
        assert [e.message for e in older] == ["event 0"]
        assert newest[0].lat == pytest.approx(CENTER[0])

    run_db(body)
