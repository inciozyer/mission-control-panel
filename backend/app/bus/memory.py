import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncIterator

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class InMemoryBus:
    """Fan-out bus inside a single process.

    Every subscriber gets its own bounded queue. A slow subscriber (for example a client on
    a bad connection) drops its oldest messages instead of slowing down the publisher.
    """

    def __init__(self, max_queue_size: int = 100) -> None:
        self._max_queue_size = max_queue_size
        self._subscribers: dict[str, set[asyncio.Queue[BaseModel]]] = defaultdict(set)

    def subscriber_count(self, topic: str) -> int:
        return len(self._subscribers[topic])

    async def publish(self, topic: str, message: BaseModel) -> None:
        for queue in list(self._subscribers[topic]):
            if queue.full():
                queue.get_nowait()
                logger.warning("Subscriber on %r is slow; dropped oldest message", topic)
            queue.put_nowait(message)

    async def subscribe(self, topic: str) -> AsyncIterator[BaseModel]:
        queue: asyncio.Queue[BaseModel] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers[topic].add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers[topic].discard(queue)
