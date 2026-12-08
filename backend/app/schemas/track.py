"""Track message schema shared by the simulator, the WebSocket stream and future ingest."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1


class TrackKind(StrEnum):
    UAV = "uav"
    UNIT = "unit"
    TARGET = "target"


class Affiliation(StrEnum):
    """Simplified affiliation, in the spirit of MIL-STD-2525 / APP-6 frames."""

    FRIEND = "friend"
    HOSTILE = "hostile"
    UNKNOWN = "unknown"


class TrackStatus(StrEnum):
    ACTIVE = "active"
    LOST = "lost"


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class Track(BaseModel):
    """Latest known state of a single tracked object."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=64)
    kind: TrackKind
    affiliation: Affiliation
    callsign: str = Field(min_length=1, max_length=32)
    lat: Latitude
    lon: Longitude
    alt_m: float = 0.0
    heading_deg: float = Field(ge=0, lt=360)
    speed_mps: float = Field(ge=0)
    status: TrackStatus = TrackStatus.ACTIVE
    source: str = "simulator"
    timestamp: datetime
    schema_version: int = SCHEMA_VERSION


class TrackBatch(BaseModel):
    """One update cycle: every track that changed during a single tick."""

    type: str = "tracks"
    tracks: list[Track]


class TrackSnapshot(BaseModel):
    """Full picture sent to a client right after it connects."""

    type: str = "snapshot"
    tracks: list[Track]
