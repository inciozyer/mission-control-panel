"""Messages external trackers send to ``/ws/ingest`` (or ``POST /api/v1/ingest``).

A tracker (for example a YOLO + Kalman drone camera pipeline) sends batches of tracks that
follow the same Track schema v1 as the simulator, so the rest of the system cannot tell them
apart. It may also describe the sensor itself (position and ground footprint of the camera)
so operators can see what the camera is looking at.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.mission import LatLon
from app.schemas.track import Latitude, Longitude, Track

SourceId = Annotated[str, Field(min_length=1, max_length=24, pattern=r"^[a-z0-9][a-z0-9-]*$")]


class SensorInfo(BaseModel):
    id: SourceId
    name: str = Field(default="", max_length=48)
    lat: Latitude
    lon: Longitude
    alt_m: float = 0.0
    heading_deg: float = Field(default=0.0, ge=0, lt=360)
    # Ground area seen by the camera, as (lat, lon) corners.
    footprint: list[LatLon] | None = Field(default=None, min_length=3, max_length=16)


class IngestBatch(BaseModel):
    type: Literal["tracks"] = "tracks"
    source: SourceId
    sensor: SensorInfo | None = None
    tracks: list[Track] = Field(default_factory=list, max_length=500)


class IngestAck(BaseModel):
    type: Literal["ack"] = "ack"
    accepted: int


class SensorMessage(BaseModel):
    """Published on the bus and forwarded to browsers when a sensor reports its state."""

    type: Literal["sensor"] = "sensor"
    sensor: SensorInfo
