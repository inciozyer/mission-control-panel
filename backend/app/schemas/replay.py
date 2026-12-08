from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.event import Event
from app.schemas.track import Affiliation, TrackKind

# [timestamp in ms since epoch, lat, lon, heading_deg, speed_mps]. Arrays instead of objects
# keep a two-hour replay of the demo scenario to a few megabytes.
ReplayPoint = tuple[int, float, float, float, float]


class ReplayTrack(BaseModel):
    id: str
    kind: TrackKind
    affiliation: Affiliation
    callsign: str
    points: list[ReplayPoint] = Field(description="Oldest first: [ts_ms, lat, lon, hdg, speed]")


class Replay(BaseModel):
    start: datetime
    end: datetime
    tracks: list[ReplayTrack]
    events: list[Event] = Field(description="Events in the window, oldest first")
