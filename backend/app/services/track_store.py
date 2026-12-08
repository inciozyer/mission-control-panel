from app.schemas.track import Track


class TrackStore:
    """Latest state of every track, used to send a snapshot to newly connected clients.

    Phase 2 will back this with PostGIS; the interface stays the same.
    """

    def __init__(self) -> None:
        self._tracks: dict[str, Track] = {}

    def upsert_many(self, tracks: list[Track]) -> None:
        for track in tracks:
            self._tracks[track.id] = track

    def get(self, track_id: str) -> Track | None:
        return self._tracks.get(track_id)

    def all(self) -> list[Track]:
        return sorted(self._tracks.values(), key=lambda t: t.id)
