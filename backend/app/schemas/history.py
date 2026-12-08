from datetime import datetime

from pydantic import BaseModel

from app.schemas.track import Track


class TrackPoint(BaseModel):
    ts: datetime
    lat: float
    lon: float
    alt_m: float
    heading_deg: float
    speed_mps: float


class NearbyTrack(BaseModel):
    track: Track
    distance_m: float
