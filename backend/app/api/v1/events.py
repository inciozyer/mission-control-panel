from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.deps import get_optional_sessionmaker, get_recent_events
from app.schemas.event import Event
from app.services import queries
from app.services.track_updater import RecentEvents

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[Event])
async def list_events(
    db: Annotated[async_sessionmaker | None, Depends(get_optional_sessionmaker)],
    recent: Annotated[RecentEvents, Depends(get_recent_events)],
    limit: Annotated[int, Query(gt=0, le=500)] = 50,
    track_id: str | None = None,
    mission_id: str | None = None,
    before: Annotated[datetime | None, Query(description="Page backwards from here")] = None,
) -> list[Event]:
    """Event log, newest first. Reads PostGIS when persistence is on, memory otherwise."""
    if db is None:
        return recent.latest(limit, track_id, mission_id)
    return await queries.list_events(db, limit, track_id, before, mission_id)
