import asyncio
import logging

from app.bus import EVENTS_TOPIC, TRACKS_TOPIC, InMemoryBus
from app.core.log_redaction import RedactTokens
from app.schemas.event import Event, EventType, Severity
from app.schemas.track import TrackBatch
from app.ws.hub import LiveHub


def test_every_client_gets_each_message_once_serialised() -> None:
    async def scenario() -> None:
        bus, hub = InMemoryBus(), LiveHub()
        clients = [hub.connect() for _ in range(3)]
        runner = asyncio.create_task(hub.run(bus))
        await asyncio.sleep(0)
        while bus.subscriber_count(EVENTS_TOPIC) == 0:
            await asyncio.sleep(0)

        await bus.publish(TRACKS_TOPIC, TrackBatch(tracks=[]))
        event = Event(
            ts="2026-01-01T00:00:00Z", type=EventType.TRACK_NEW, severity=Severity.INFO, message="x"
        )
        await bus.publish(EVENTS_TOPIC, event)
        await asyncio.sleep(0.01)

        for queue in clients:
            first, second = queue.get_nowait(), queue.get_nowait()
            assert '"type":"tracks"' in first.text
            assert '"type":"event"' in second.text
        runner.cancel()

    asyncio.run(scenario())


def test_slow_client_drops_oldest_messages_and_others_are_unaffected() -> None:
    hub = LiveHub(queue_size=2)
    slow, fast = hub.connect(), hub.connect()
    for i in range(3):
        hub.broadcast(f"m{i}")
        if i < 2:
            assert fast.get_nowait().text == f"m{i}"

    assert [slow.get_nowait().text, slow.get_nowait().text] == ["m1", "m2"]
    assert hub.dropped == 1
    hub.disconnect(slow)
    assert hub.client_count == 1


def test_tokens_are_masked_in_logs() -> None:
    record = logging.LogRecord(
        "uvicorn.error",
        logging.INFO,
        "",
        0,
        '%s - "WebSocket %s" [accepted]',
        ("127.0.0.1:5000", "/ws/live?token=abc.def.ghi&x=1"),
        None,
    )
    RedactTokens().filter(record)
    assert record.getMessage() == '127.0.0.1:5000 - "WebSocket /ws/live?token=***&x=1" [accepted]'
