import asyncio

from app.bus import InMemoryBus
from app.schemas.track import TrackBatch


async def _collect(bus: InMemoryBus, topic: str, count: int) -> list[TrackBatch]:
    received = []
    async for message in bus.subscribe(topic):
        received.append(message)
        if len(received) == count:
            break
    return received


def test_every_subscriber_receives_published_messages() -> None:
    async def scenario() -> None:
        bus = InMemoryBus()
        consumers = [asyncio.create_task(_collect(bus, "tracks", 2)) for _ in range(2)]
        await asyncio.sleep(0)  # let both consumers subscribe
        assert bus.subscriber_count("tracks") == 2

        await bus.publish("tracks", TrackBatch(tracks=[]))
        await bus.publish("tracks", TrackBatch(tracks=[]))

        results = await asyncio.gather(*consumers)
        assert [len(r) for r in results] == [2, 2]
        assert bus.subscriber_count("tracks") == 0

    asyncio.run(scenario())


def test_slow_subscriber_drops_oldest_message() -> None:
    async def scenario() -> None:
        bus = InMemoryBus(max_queue_size=2)
        stream = bus.subscribe("tracks")
        first = asyncio.create_task(anext(stream))
        await asyncio.sleep(0)
        await bus.publish("tracks", TrackBatch(type="a", tracks=[]))
        assert (await first).type == "a"

        for name in ("b", "c", "d"):
            await bus.publish("tracks", TrackBatch(type=name, tracks=[]))

        assert (await anext(stream)).type == "c"
        assert (await anext(stream)).type == "d"
        await stream.aclose()

    asyncio.run(scenario())
