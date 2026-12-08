from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.deps import get_sessionmaker, get_track_store
from app.schemas.history import NearbyTrack, TrackPoint
from app.schemas.track import Track
from app.services import queries
from app.services.track_store import TrackStore

router = APIRouter(prefix="/tracks", tags=["tracks"])

Store = Annotated[TrackStore, Depends(get_track_store)]
Db = Annotated[async_sessionmaker, Depends(get_sessionmaker)]


@router.get("", response_model=list[Track])
async def list_tracks(store: Store) -> list[Track]:
    """Latest known state of every track."""
    return store.all()


@router.get("/near", response_model=list[NearbyTrack])
async def tracks_near(
    db: Db,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius_m: Annotated[float, Query(gt=0, le=100_000)] = 5_000,
) -> list[NearbyTrack]:
    """Tracks within ``radius_m`` of a point, nearest first (PostGIS ``ST_DWithin``)."""
    return await queries.tracks_near(db, lat, lon, radius_m)


@router.get("/{track_id}", response_model=Track)
async def get_track(track_id: str, store: Store) -> Track:
    track = store.get(track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    return track


@router.get("/{track_id}/history", response_model=list[TrackPoint])
async def track_history(
    track_id: str,
    db: Db,
    minutes: Annotated[int, Query(gt=0, le=24 * 60)] = 10,
) -> list[TrackPoint]:
    """Recorded positions of one track over the last ``minutes`` minutes, oldest first."""
    since = datetime.now(UTC) - timedelta(minutes=minutes)
    return await queries.track_history(db, track_id, since)
