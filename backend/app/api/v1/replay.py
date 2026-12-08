from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.deps import get_sessionmaker
from app.schemas.replay import Replay
from app.services import queries

router = APIRouter(prefix="/replay", tags=["replay"])

MAX_WINDOW = timedelta(hours=2)
DEFAULT_WINDOW = timedelta(minutes=15)


@router.get("", response_model=Replay)
async def get_replay(
    db: Annotated[async_sessionmaker, Depends(get_sessionmaker)],
    start: Annotated[datetime | None, Query(description="Default: 15 minutes before end")] = None,
    end: Annotated[datetime | None, Query(description="Default: now")] = None,
) -> Replay:
    """Recorded tracks and events of a time window (at most two hours) for playback."""
    end = end or datetime.now(UTC)
    start = start or end - DEFAULT_WINDOW
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Times need a time zone")
    if start >= end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "start must be before end")
    if end - start > MAX_WINDOW:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Window is limited to 2 hours")
    return await queries.replay(db, start, end)
