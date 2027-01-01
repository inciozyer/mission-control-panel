from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bus import GEOFENCES_TOPIC
from app.core.auth import Commander, CurrentUser
from app.core.deps import get_sessionmaker
from app.models import GeofenceRecord
from app.schemas.geofence import Geofence, GeofenceChange, GeofenceIn, GeofenceUpdate
from app.services import geofences
from app.services.demo import MAX_GEOFENCES, demo_capacity

router = APIRouter(prefix="/geofences", tags=["geofences"])

Db = Annotated[async_sessionmaker, Depends(get_sessionmaker)]


async def _announce(request: Request, change: str, geofence: Geofence) -> None:
    await request.app.state.bus.publish(
        GEOFENCES_TOPIC, GeofenceChange(change=change, geofence=geofence)
    )


@router.get("", response_model=list[Geofence])
async def list_geofences(_: CurrentUser, db: Db) -> list[Geofence]:
    """Restricted areas. Every signed-in user sees them; commanders and admins manage them."""
    return await geofences.list_geofences(db)


@router.post(
    "",
    response_model=Geofence,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(demo_capacity(GeofenceRecord, MAX_GEOFENCES))],
)
async def create_geofence(request: Request, user: Commander, db: Db, data: GeofenceIn) -> Geofence:
    geofence = await geofences.create_geofence(db, data, user.user_id)
    await _announce(request, "upsert", geofence)
    return geofence


@router.patch("/{geofence_id}", response_model=Geofence)
async def update_geofence(
    request: Request, _: Commander, db: Db, geofence_id: str, data: GeofenceUpdate
) -> Geofence:
    """Switch a restricted area on or off without deleting it."""
    geofence = await geofences.set_active(db, geofence_id, data.active)
    if geofence is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Geofence not found")
    await _announce(request, "upsert", geofence)
    return geofence


@router.delete("/{geofence_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_geofence(request: Request, _: Commander, db: Db, geofence_id: str) -> Response:
    geofence = await geofences.get_geofence(db, geofence_id)
    if geofence is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Geofence not found")
    await geofences.delete_geofence(db, geofence_id)
    await _announce(request, "delete", geofence)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
