"""Deletes old recordings. One position row per track per second adds up to about 860,000
rows a day for the demo scenario, so a server that runs for weeks needs a limit."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models import EventRecord, TrackPosition, TrackRecord

logger = logging.getLogger(__name__)

INTERVAL_S = 600.0


async def delete_older_than(db: async_sessionmaker, cutoff: datetime) -> None:
    async with db.begin() as session:
        await session.execute(delete(TrackPosition).where(TrackPosition.ts < cutoff))
        await session.execute(delete(EventRecord).where(EventRecord.ts < cutoff))
        # Camera trackers create a new id for every object; drop the ones long gone.
        await session.execute(delete(TrackRecord).where(TrackRecord.updated_at < cutoff))


async def run_retention(
    db: async_sessionmaker, keep: timedelta, interval_s: float = INTERVAL_S
) -> None:
    while True:
        try:
            await delete_older_than(db, datetime.now(UTC) - keep)
        except Exception:
            logger.exception("Could not delete old recordings")
        await asyncio.sleep(interval_s)
