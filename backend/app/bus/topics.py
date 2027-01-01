"""Topic names and the message model carried on each one.

Network buses (Redis) need to know which model to rebuild from JSON; keeping the mapping in
one place also documents what flows through the system.
"""

from pydantic import BaseModel

from app.schemas.auth import SessionsRevoked
from app.schemas.event import Event
from app.schemas.geofence import GeofenceChange
from app.schemas.ingest import SensorMessage
from app.schemas.mission import MissionChange
from app.schemas.track import TrackBatch

TRACKS_TOPIC = "tracks"
EVENTS_TOPIC = "events"
MISSIONS_TOPIC = "missions"
GEOFENCES_TOPIC = "geofences"
SENSORS_TOPIC = "sensors"
# Internal: never forwarded to browsers.
SESSIONS_TOPIC = "sessions"

TOPIC_MODELS: dict[str, type[BaseModel]] = {
    TRACKS_TOPIC: TrackBatch,
    EVENTS_TOPIC: Event,
    MISSIONS_TOPIC: MissionChange,
    GEOFENCES_TOPIC: GeofenceChange,
    SENSORS_TOPIC: SensorMessage,
    SESSIONS_TOPIC: SessionsRevoked,
}
