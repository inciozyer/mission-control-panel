from fastapi import APIRouter, Depends

from app.api.v1 import (
    audit,
    auth,
    events,
    geofences,
    health,
    ingest,
    missions,
    replay,
    tracks,
    users,
)
from app.core.auth import get_principal
from app.core.rate_limit import limit_api

api_router = APIRouter(prefix="/api/v1")
limited = [Depends(limit_api)]
# Public
api_router.include_router(health.router)
api_router.include_router(auth.router, dependencies=limited)
# Machine clients (trackers) authenticate with an API key inside the router
api_router.include_router(ingest.router)
# Any signed-in user
signed_in = [*limited, Depends(get_principal)]
api_router.include_router(tracks.router, dependencies=signed_in)
api_router.include_router(events.router, dependencies=signed_in)
api_router.include_router(replay.router, dependencies=signed_in)
api_router.include_router(ingest.sensors_router, dependencies=signed_in)
# Role checks happen inside these routers
api_router.include_router(missions.router, dependencies=limited)
api_router.include_router(geofences.router, dependencies=limited)
api_router.include_router(users.router, dependencies=limited)
api_router.include_router(audit.router, dependencies=limited)
