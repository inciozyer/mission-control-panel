"""Operational events shown in the event log (new track, lost track, proximity alerts...)."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class EventType(StrEnum):
    TRACK_NEW = "track_new"
    TRACK_LOST = "track_lost"
    TRACK_REACQUIRED = "track_reacquired"
    TARGET_DETECTED = "target_detected"
    PROXIMITY_ALERT = "proximity_alert"
    PROXIMITY_CLEARED = "proximity_cleared"
    MISSION_SUBMITTED = "mission_submitted"
    MISSION_APPROVED = "mission_approved"
    MISSION_REJECTED = "mission_rejected"
    MISSION_ACTIVATED = "mission_activated"
    MISSION_COMPLETED = "mission_completed"
    MISSION_ABORTED = "mission_aborted"
    GEOFENCE_ENTERED = "geofence_entered"
    GEOFENCE_EXITED = "geofence_exited"
    MISSION_ZONE_EXIT = "mission_zone_exit"
    MISSION_ZONE_RETURN = "mission_zone_return"


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Event(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    ts: datetime
    type: EventType
    severity: Severity
    message: str
    track_id: str | None = None
    related_track_id: str | None = None
    mission_id: str | None = None
    geofence_id: str | None = None
    lat: float | None = None
    lon: float | None = None


class EventMessage(BaseModel):
    """Envelope used on the live WebSocket."""

    type: str = "event"
    event: Event
