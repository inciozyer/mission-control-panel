from collections import Counter, deque
from datetime import UTC, datetime, timedelta

from app.bus import EVENTS_TOPIC, TRACKS_TOPIC, MessageBus
from app.core.metrics import TRACKS
from app.schemas.event import Event
from app.schemas.track import TrackBatch, TrackKind
from app.services.track_store import TrackStore


class RecentEvents:
    """Newest events in memory; serves the event log when persistence is disabled."""

    def __init__(self, maxlen: int = 500) -> None:
        self._events: deque[Event] = deque(maxlen=maxlen)

    def add(self, event: Event) -> None:
        self._events.append(event)

    def latest(
        self, limit: int, track_id: str | None = None, mission_id: str | None = None
    ) -> list[Event]:
        newest_first = reversed(self._events)
        if mission_id:
            newest_first = (e for e in newest_first if e.mission_id == mission_id)
        if track_id:
            newest_first = (e for e in newest_first if track_id in (e.track_id, e.related_track_id))
        return [e for _, e in zip(range(limit), newest_first, strict=False)]


async def keep_store_updated(
    bus: MessageBus, store: TrackStore, external_retention_s: float = 120.0
) -> None:
    """Bus consumer that keeps the latest state of each track. Runs until cancelled."""
    async for message in bus.subscribe(TRACKS_TOPIC):
        if isinstance(message, TrackBatch):
            store.upsert_many(message.tracks)
            store.prune_external(datetime.now(UTC) - timedelta(seconds=external_retention_s))
            counts = Counter(track.kind for track in store.all())
            for kind in TrackKind:
                TRACKS.labels(kind.value).set(counts[kind])


async def keep_recent_events(bus: MessageBus, recent: RecentEvents) -> None:
    async for message in bus.subscribe(EVENTS_TOPIC):
        if isinstance(message, Event):
            recent.add(message)
