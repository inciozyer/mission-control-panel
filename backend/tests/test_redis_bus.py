import asyncio

import pytest

from app.bus import EVENTS_TOPIC, TRACKS_TOPIC
from app.bus.redis import RedisBus
from app.schemas.track import TrackBatch

pytestmark = pytest.mark.redis


def test_messages_round_trip_through_redis(redis_url: str) -> None:
    async def scenario() -> None:
        bus = RedisBus.from_url(redis_url)
        try:
            stream = bus.subscribe(TRACKS_TOPIC)
            first = asyncio.create_task(anext(stream))
            await asyncio.sleep(0.2)  # let the subscription reach Redis

            await bus.publish(EVENTS_TOPIC, TrackBatch(tracks=[]))  # other topic: ignored
            await bus.publish(TRACKS_TOPIC, TrackBatch(type="tracks", tracks=[]))

            received = await asyncio.wait_for(first, timeout=2)
            assert isinstance(received, TrackBatch)
            await stream.aclose()
        finally:
            await bus.close()

    asyncio.run(scenario())
