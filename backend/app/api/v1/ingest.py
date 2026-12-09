from fastapi import APIRouter, Request

from app.core.ingest_auth import IngestKey
from app.schemas.ingest import IngestAck, IngestBatch, SensorInfo
from app.services.ingest import publish_batch

router = APIRouter(tags=["ingest"])
sensors_router = APIRouter(tags=["sensors"])


@router.post("/ingest", response_model=IngestAck)
async def ingest_batch(request: Request, _: IngestKey, batch: IngestBatch) -> IngestAck:
    """One batch over HTTP, for trackers that cannot keep a WebSocket open."""
    state = request.app.state
    return IngestAck(accepted=await publish_batch(state.bus, state.sensor_store, batch))


@sensors_router.get("/sensors", response_model=list[SensorInfo])
async def list_sensors(request: Request) -> list[SensorInfo]:
    """Sensors that reported in the last minute (camera position and ground footprint)."""
    return request.app.state.sensor_store.recent()
