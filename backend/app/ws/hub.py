"""Fan-out of the live picture to every WebSocket client of this process.

The hub holds ONE bus subscription per topic and serialises each message ONCE, then copies
the text into a small queue per client. Before this, every client opened its own Redis
subscriptions: the load test showed that about 25 clients used up the Redis connection
pool (100 connections) and the simulator could no longer publish. With the hub the number
of Redis connections no longer depends on the number of clients.
"""

import asyncio
import logging
from datetime import datetime
from typing import NamedTuple

from app.bus import (
    EVENTS_TOPIC,
    GEOFENCES_TOPIC,
    MISSIONS_TOPIC,
    SENSORS_TOPIC,
    TRACKS_TOPIC,
    MessageBus,
)
from app.core.metrics import BUS_MESSAGES, EVENTS, LIVE_CLIENTS, LIVE_DROPPED
from app.schemas.event import Event, EventMessage
from app.schemas.track import TrackBatch
from app.services.track_store import SIMULATOR_SOURCE

logger = logging.getLogger(__name__)

LIVE_TOPICS = (TRACKS_TOPIC, EVENTS_TOPIC, MISSIONS_TOPIC, GEOFENCES_TOPIC, SENSORS_TOPIC)


class Outgoing(NamedTuple):
    text: str
    # When the simulator made this update; None for everything else.
    created_at: datetime | None = None


def _simulator_tick(message: object) -> datetime | None:
    """Other trackers run on other machines: their clocks would distort the latency."""
    if isinstance(message, TrackBatch) and message.tracks:
        first = message.tracks[0]
        return first.timestamp if first.source == SIMULATOR_SOURCE else None
    return None


class LiveHub:
    def __init__(self, queue_size: int = 256) -> None:
        self._queue_size = queue_size
        self._clients: set[asyncio.Queue[Outgoing]] = set()
        self.dropped = 0

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def connect(self) -> asyncio.Queue[Outgoing]:
        queue: asyncio.Queue[Outgoing] = asyncio.Queue(maxsize=self._queue_size)
        self._clients.add(queue)
        LIVE_CLIENTS.inc()
        return queue

    def disconnect(self, queue: asyncio.Queue[Outgoing]) -> None:
        if queue in self._clients:
            self._clients.remove(queue)
            LIVE_CLIENTS.dec()

    def broadcast(self, text: str, created_at: datetime | None = None) -> None:
        message = Outgoing(text, created_at)
        for queue in self._clients:
            if queue.full():
                # A slow client loses its oldest message instead of slowing everyone down.
                # The browser reloads events and missions when it reconnects.
                queue.get_nowait()
                self.dropped += 1
                LIVE_DROPPED.inc()
            queue.put_nowait(message)

    async def run(self, bus: MessageBus) -> None:
        async def forward(topic: str) -> None:
            async for message in bus.subscribe(topic):
                BUS_MESSAGES.labels(topic).inc()
                created_at = _simulator_tick(message)
                if isinstance(message, Event):
                    EVENTS.labels(message.type.value, message.severity.value).inc()
                    message = EventMessage(event=message)
                self.broadcast(message.model_dump_json(), created_at)

        async with asyncio.TaskGroup() as group:
            for topic in LIVE_TOPICS:
                group.create_task(forward(topic))
