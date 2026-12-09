"""Fan-out of the live picture to every WebSocket client of this process.

The hub holds ONE bus subscription per topic and serialises each message ONCE, then copies
the text into a small queue per client. Before this, every client opened its own Redis
subscriptions: the load test showed that about 25 clients used up the Redis connection
pool (100 connections) and the simulator could no longer publish. With the hub the number
of Redis connections no longer depends on the number of clients.
"""

import asyncio
import logging

from app.bus import (
    EVENTS_TOPIC,
    GEOFENCES_TOPIC,
    MISSIONS_TOPIC,
    SENSORS_TOPIC,
    TRACKS_TOPIC,
    MessageBus,
)
from app.schemas.event import Event, EventMessage

logger = logging.getLogger(__name__)

LIVE_TOPICS = (TRACKS_TOPIC, EVENTS_TOPIC, MISSIONS_TOPIC, GEOFENCES_TOPIC, SENSORS_TOPIC)


class LiveHub:
    def __init__(self, queue_size: int = 256) -> None:
        self._queue_size = queue_size
        self._clients: set[asyncio.Queue[str]] = set()
        self.dropped = 0

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def connect(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=self._queue_size)
        self._clients.add(queue)
        return queue

    def disconnect(self, queue: asyncio.Queue[str]) -> None:
        self._clients.discard(queue)

    def broadcast(self, text: str) -> None:
        for queue in self._clients:
            if queue.full():
                # A slow client loses its oldest message instead of slowing everyone down.
                # The browser reloads events and missions when it reconnects.
                queue.get_nowait()
                self.dropped += 1
            queue.put_nowait(text)

    async def run(self, bus: MessageBus) -> None:
        async def forward(topic: str) -> None:
            async for message in bus.subscribe(topic):
                if isinstance(message, Event):
                    message = EventMessage(event=message)
                self.broadcast(message.model_dump_json())

        async with asyncio.TaskGroup() as group:
            for topic in LIVE_TOPICS:
                group.create_task(forward(topic))
