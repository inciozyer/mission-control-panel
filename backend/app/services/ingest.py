"""Turns batches from external trackers into ordinary bus messages."""

from datetime import UTC, datetime

from app.bus import SENSORS_TOPIC, TRACKS_TOPIC, MessageBus
from app.core.metrics import INGEST_TRACKS
from app.schemas.ingest import IngestBatch, SensorInfo, SensorMessage
from app.schemas.track import Track, TrackBatch


def namespaced(track: Track, source: str) -> Track:
    """Prefix the id with the source and stamp the source, so two cameras that both number
    their tracks from 1 never collide with each other or with the simulator."""
    prefix = f"{source}-"
    track_id = track.id if track.id.startswith(prefix) else f"{prefix}{track.id}"
    return track.model_copy(update={"id": track_id[:64], "source": source})


class SensorStore:
    """Latest state of each sensor, served to browsers when they (re)connect."""

    def __init__(self) -> None:
        self._sensors: dict[str, tuple[SensorInfo, datetime]] = {}

    def update(self, sensor: SensorInfo, now: datetime | None = None) -> None:
        self._sensors[sensor.id] = (sensor, now or datetime.now(UTC))

    def recent(self, max_age_s: float = 60, now: datetime | None = None) -> list[SensorInfo]:
        now = now or datetime.now(UTC)
        return [
            s for s, seen in self._sensors.values() if (now - seen).total_seconds() <= max_age_s
        ]


async def publish_batch(bus: MessageBus, sensors: SensorStore, batch: IngestBatch) -> int:
    if batch.sensor is not None:
        sensors.update(batch.sensor)
        await bus.publish(SENSORS_TOPIC, SensorMessage(sensor=batch.sensor))
    tracks = [namespaced(track, batch.source) for track in batch.tracks]
    if tracks:
        await bus.publish(TRACKS_TOPIC, TrackBatch(tracks=tracks))
        INGEST_TRACKS.inc(len(tracks))
    return len(tracks)
