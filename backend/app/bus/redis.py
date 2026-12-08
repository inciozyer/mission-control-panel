import logging
from collections.abc import AsyncIterator

from pydantic import BaseModel
from redis.asyncio import Redis

from app.bus.topics import TOPIC_MODELS

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "mcp:"


class RedisBus:
    """MessageBus over Redis Pub/Sub, so several backend processes share one stream.

    Pub/Sub is fire-and-forget: a subscriber that is offline misses messages. That matches
    live tracking (only the newest position matters); durable history lives in PostGIS.
    """

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    @classmethod
    def from_url(cls, url: str) -> "RedisBus":
        return cls(Redis.from_url(url))

    async def ping(self) -> None:
        await self._redis.ping()

    async def close(self) -> None:
        await self._redis.aclose()

    async def publish(self, topic: str, message: BaseModel) -> None:
        await self._redis.publish(CHANNEL_PREFIX + topic, message.model_dump_json())

    async def subscribe(self, topic: str) -> AsyncIterator[BaseModel]:
        model = TOPIC_MODELS[topic]
        pubsub = self._redis.pubsub(ignore_subscribe_messages=True)
        await pubsub.subscribe(CHANNEL_PREFIX + topic)
        try:
            async for raw in pubsub.listen():
                try:
                    yield model.model_validate_json(raw["data"])
                except ValueError:
                    logger.warning("Dropping malformed message on %r", topic)
        finally:
            await pubsub.unsubscribe()
            await pubsub.aclose()
