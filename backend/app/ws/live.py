import asyncio
import contextlib
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.deps import get_track_store
from app.core.security import InvalidTokenError, decode_access_token
from app.schemas.track import TrackSnapshot
from app.ws.hub import LiveHub

logger = logging.getLogger(__name__)

router = APIRouter()

# Application-defined close code (4000-4999 range) the frontend treats as "log in again".
CLOSE_UNAUTHORIZED = 4401


@router.websocket("/ws/live")
async def live(websocket: WebSocket, token: str = "") -> None:
    """Live picture: one ``snapshot``, then ``tracks``, ``event``, ``mission`` and
    ``geofence`` messages.

    Browsers cannot set headers on WebSockets, so the access token comes as ``?token=``.
    """
    await websocket.accept()
    try:
        user = decode_access_token(token, websocket.app.state.settings.jwt_secret)
    except InvalidTokenError:
        await websocket.close(code=CLOSE_UNAUTHORIZED, reason="Invalid or expired token")
        return
    logger.info("Live client connected: %s (%s)", user.username, user.role)

    hub: LiveHub = websocket.app.state.live_hub
    # Register before taking the snapshot so no update falls between the two.
    queue = hub.connect()

    async def send() -> None:
        snapshot = TrackSnapshot(tracks=get_track_store(websocket).all())
        await websocket.send_text(snapshot.model_dump_json())
        while True:
            await websocket.send_text(await queue.get())

    sender = asyncio.create_task(send())
    try:
        # The client does not send commands yet; reading lets us notice when it disconnects.
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.debug("Live client disconnected")
    finally:
        hub.disconnect(queue)
        sender.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await sender
