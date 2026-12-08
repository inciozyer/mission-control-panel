from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.mission import LatLon


class GeofenceIn(BaseModel):
    """A restricted area: any track entering it raises an alert."""

    name: str = Field(min_length=3, max_length=80)
    polygon: list[LatLon] = Field(min_length=3, max_length=100)
    active: bool = True


class GeofenceUpdate(BaseModel):
    active: bool


class Geofence(BaseModel):
    id: str
    name: str
    polygon: list[tuple[float, float]]
    active: bool
    created_by: str
    created_at: datetime


class GeofenceChange(BaseModel):
    type: Literal["geofence"] = "geofence"
    change: Literal["upsert", "delete"]
    geofence: Geofence
