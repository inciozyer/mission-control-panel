from collections.abc import AsyncIterator
from typing import Protocol

from pydantic import BaseModel


class MessageBus(Protocol):
    """Publish/subscribe abstraction.

    Phase 1 uses :class:`InMemoryBus`. Phase 2 adds a Redis implementation with the same
    interface, so producers (simulator, ingest) and consumers (WebSocket, persistence)
    never need to change.
    """

    async def publish(self, topic: str, message: BaseModel) -> None: ...

    def subscribe(self, topic: str) -> AsyncIterator[BaseModel]: ...
