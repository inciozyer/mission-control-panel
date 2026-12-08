from fastapi import APIRouter, Depends

from app.api.v1 import auth, events, geofences, health, missions, replay, tracks, users
from app.core.auth import get_principal

api_router = APIRouter(prefix="/api/v1")
# Public
api_router.include_router(health.router)
api_router.include_router(auth.router)
# Any signed-in user
signed_in = [Depends(get_principal)]
api_router.include_router(tracks.router, dependencies=signed_in)
api_router.include_router(events.router, dependencies=signed_in)
api_router.include_router(replay.router, dependencies=signed_in)
# Role checks happen inside these routers
api_router.include_router(missions.router)
api_router.include_router(geofences.router)
api_router.include_router(users.router)
