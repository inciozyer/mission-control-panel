import asyncio
import contextlib
import logging
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ValidationError

from app.core.deps import get_session_guard, get_track_store
from app.core.metrics import LIVE_LATENCY, LIVE_SENT
from app.core.security import InvalidTokenError, read_access_token
from app.schemas.auth import Principal
from app.schemas.track import TrackSnapshot
from app.ws.hub import LiveHub

logger = logging.getLogger(__name__)

router = APIRouter()

# Application-defined close code (4000-4999 range) the frontend treats as "log in again".
CLOSE_UNAUTHORIZED = 4401


class AuthMessage(BaseModel):
    type: Literal["auth"]
    token: str


def _renewed_expiry(websocket: WebSocket, text: str, user: Principal) -> datetime | None:
    """The new expiry if the message is a valid renewal for the session of this connection."""
    try:
        message = AuthMessage.model_validate_json(text)
        token = read_access_token(message.token, websocket.app.state.settings.jwt_secret)
    except (ValidationError, InvalidTokenError):
        return None
    return token.expires_at if token.principal.session_id == user.session_id else None


@router.websocket("/ws/live")
async def live(websocket: WebSocket, token: str = "") -> None:
    """Live picture: one ``snapshot``, then ``tracks``, ``event``, ``mission`` and
    ``geofence`` messages.

    Browsers cannot set headers on WebSockets, so the access token comes as ``?token=``.
    Before it expires the client sends ``{"type": "auth", "token": "<new token>"}`` to stay
    connected. The connection closes with 4401 when the token expires or the session ends.
    """
    await websocket.accept()
    try:
        user, expires_at = read_access_token(token, websocket.app.state.settings.jwt_secret)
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
        LIVE_SENT.inc()
        while True:
            message = await queue.get()
            await websocket.send_text(message.text)
            LIVE_SENT.inc()
            if message.created_at is not None:
                latency = (datetime.now(UTC) - message.created_at).total_seconds()
                LIVE_LATENCY.observe(max(0.0, latency))

    async def receive() -> None:
        """Runs until the client disconnects."""
        nonlocal expires_at
        with contextlib.suppress(WebSocketDisconnect):
            while True:
                renewed = _renewed_expiry(websocket, await websocket.receive_text(), user)
                expires_at = renewed or expires_at

    with get_session_guard(websocket).watch(user.session_id) as ended:
        sender = asyncio.create_task(send())
        receiver = asyncio.create_task(receive())
        session_end = asyncio.create_task(ended.wait())
        try:
            # A renewal moves the deadline, so look at it again each time the old one passes.
            while (left := (expires_at - datetime.now(UTC)).total_seconds()) > 0:
                done, _ = await asyncio.wait(
                    {receiver, session_end}, timeout=left, return_when=asyncio.FIRST_COMPLETED
                )
                if done:
                    break
        finally:
            hub.disconnect(queue)
            connected = not receiver.done()
            for task in (sender, receiver, session_end):
                task.cancel()
            await asyncio.gather(sender, receiver, session_end, return_exceptions=True)
        if connected:
            with contextlib.suppress(RuntimeError):  # the client left at this very moment
                await websocket.close(code=CLOSE_UNAUTHORIZED, reason="Session has ended")
    logger.debug("Live client disconnected")
