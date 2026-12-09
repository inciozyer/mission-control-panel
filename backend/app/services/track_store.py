from datetime import datetime

from app.schemas.track import Track

SIMULATOR_SOURCE = "simulator"


class TrackStore:
    """Latest state of every track, used to send a snapshot to newly connected clients.

    Tracks from external trackers are forgotten some time after their last update: a camera
    tracker creates a new id for every object it sees, and old ones would pile up on the map.
    Simulated tracks stay, so their dropouts remain visible as "lost".
    """

    def __init__(self) -> None:
        self._tracks: dict[str, Track] = {}

    def upsert_many(self, tracks: list[Track]) -> None:
        for track in tracks:
            self._tracks[track.id] = track

    def prune_external(self, older_than: datetime) -> list[str]:
        gone = [
            t.id
            for t in self._tracks.values()
            if t.source != SIMULATOR_SOURCE and t.timestamp < older_than
        ]
        for track_id in gone:
            del self._tracks[track_id]
        return gone

    def get(self, track_id: str) -> Track | None:
        return self._tracks.get(track_id)

    def all(self) -> list[Track]:
        return sorted(self._tracks.values(), key=lambda t: t.id)
