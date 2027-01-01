import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.core.ingest_auth import key_is_valid
from app.core.metrics import INGEST_CONNECTIONS
from app.schemas.ingest import IngestAck, IngestBatch
from app.services.ingest import publish_batch
from app.ws.live import CLOSE_UNAUTHORIZED

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/ingest")
async def ingest(websocket: WebSocket, key: str = "") -> None:
    """Track input from external trackers.

    Send ``IngestBatch`` JSON messages; each is answered with an ``ack`` (or an ``error``
    for a message that does not match the schema; the connection stays open).
    Authenticate with the ``X-API-Key`` header (or ``?key=`` where headers are not possible).
    """
    await websocket.accept()
    if not key_is_valid(websocket, websocket.headers.get("x-api-key") or key):
        await websocket.close(code=CLOSE_UNAUTHORIZED, reason="Invalid or missing API key")
        return

    bus = websocket.app.state.bus
    sensors = websocket.app.state.sensor_store
    source = None
    INGEST_CONNECTIONS.inc()
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                batch = IngestBatch.model_validate_json(raw)
            except ValidationError as exc:
                errors = exc.errors(include_url=False, include_context=False, include_input=False)
                await websocket.send_json({"type": "error", "errors": errors[:5]})
                continue
            if source != batch.source:
                source = batch.source
                logger.info("Ingest source connected: %s", source)
            accepted = await publish_batch(bus, sensors, batch)
            await websocket.send_text(IngestAck(accepted=accepted).model_dump_json())
    except WebSocketDisconnect:
        logger.info("Ingest source disconnected: %s", source)
    finally:
        INGEST_CONNECTIONS.dec()
