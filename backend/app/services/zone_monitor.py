"""Area rules: restricted areas (geofences) and mission zones.

- geofence_entered / geofence_exited: any track crossing the border of an active restricted
  area. Entering is critical for hostile tracks and a warning for everything else.
- mission_zone_exit / mission_zone_return: the asset of an *active* mission leaves (or comes
  back into) the zone drawn on its plan.

A state change needs ``confirm_updates`` consecutive position reports on the new side of the
border, so a track that hovers on the line does not flood the event log (debounce).
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bus import EVENTS_TOPIC, GEOFENCES_TOPIC, MISSIONS_TOPIC, TRACKS_TOPIC, MessageBus
from app.core.geo import point_in_polygon
from app.schemas.event import Event, EventType, Severity
from app.schemas.geofence import Geofence, GeofenceChange
from app.schemas.mission import Mission, MissionChange, MissionStatus
from app.schemas.track import Affiliation, Track, TrackBatch
from app.services import geofences, missions


@dataclass
class _Border:
    """Confirmed side of one border for one track, plus the debounce counter."""

    inside: bool
    pending: int = 0


@dataclass
class _Area:
    polygon: list[tuple[float, float]]
    name: str
    borders: dict[str, _Border] = field(default_factory=dict)


class ZoneMonitor:
    def __init__(self, confirm_updates: int = 2) -> None:
        self.confirm_updates = max(1, confirm_updates)
        self._fences: dict[str, _Area] = {}
        self._missions: dict[str, tuple[_Area, str]] = {}  # mission id -> (zone, asset id)

    # --- configuration ------------------------------------------------------------------

    def set_geofence(self, geofence: Geofence) -> None:
        if not geofence.active:
            self.remove_geofence(geofence.id)
            return
        current = self._fences.get(geofence.id)
        if current is None or current.polygon != geofence.polygon:
            self._fences[geofence.id] = _Area(geofence.polygon, geofence.name)
        else:
            current.name = geofence.name

    def remove_geofence(self, geofence_id: str) -> None:
        self._fences.pop(geofence_id, None)

    def set_mission(self, mission: Mission) -> None:
        if (
            mission.status != MissionStatus.ACTIVE
            or mission.zone is None
            or mission.asset_track_id is None
        ):
            self.remove_mission(mission.id)
            return
        if mission.id not in self._missions:
            self._missions[mission.id] = (
                _Area(mission.zone, mission.name),
                mission.asset_track_id,
            )

    def remove_mission(self, mission_id: str) -> None:
        self._missions.pop(mission_id, None)

    @property
    def geofence_ids(self) -> set[str]:
        return set(self._fences)

    @property
    def mission_ids(self) -> set[str]:
        return set(self._missions)

    # --- rules ----------------------------------------------------------------------------

    def _crossed(self, area: _Area, track: Track, start_inside: bool) -> bool | None:
        """Return the new side when a crossing is confirmed, otherwise None."""
        border = area.borders.setdefault(track.id, _Border(inside=start_inside))
        inside = point_in_polygon((track.lat, track.lon), area.polygon)
        if inside == border.inside:
            border.pending = 0
            return None
        border.pending += 1
        if border.pending < self.confirm_updates:
            return None
        border.inside, border.pending = inside, 0
        return inside

    def process(self, tracks: list[Track], now: datetime) -> list[Event]:
        events: list[Event] = []
        for track in tracks:
            for fence_id, fence in self._fences.items():
                # Unknown tracks start "outside": entering must be confirmed like any crossing.
                crossed = self._crossed(fence, track, start_inside=False)
                if crossed is True:
                    hostile = track.affiliation == Affiliation.HOSTILE
                    events.append(
                        _event(
                            EventType.GEOFENCE_ENTERED,
                            Severity.CRITICAL if hostile else Severity.WARNING,
                            now,
                            track,
                            f"{track.callsign} entered restricted area {fence.name}",
                            geofence_id=fence_id,
                        )
                    )
                elif crossed is False:
                    events.append(
                        _event(
                            EventType.GEOFENCE_EXITED,
                            Severity.INFO,
                            now,
                            track,
                            f"{track.callsign} left restricted area {fence.name}",
                            geofence_id=fence_id,
                        )
                    )

            for mission_id, (zone, asset_id) in self._missions.items():
                if track.id != asset_id:
                    continue
                # The asset is assumed inside its zone until reports say otherwise.
                crossed = self._crossed(zone, track, start_inside=True)
                if crossed is False:
                    events.append(
                        _event(
                            EventType.MISSION_ZONE_EXIT,
                            Severity.WARNING,
                            now,
                            track,
                            f"{track.callsign} left the zone of mission '{zone.name}'",
                            mission_id=mission_id,
                        )
                    )
                elif crossed is True:
                    events.append(
                        _event(
                            EventType.MISSION_ZONE_RETURN,
                            Severity.INFO,
                            now,
                            track,
                            f"{track.callsign} is back in the zone of mission '{zone.name}'",
                            mission_id=mission_id,
                        )
                    )
        return events

    # --- runtime --------------------------------------------------------------------------

    async def run(
        self,
        bus: MessageBus,
        db: async_sessionmaker | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Load areas from the database, then follow track, geofence and mission changes."""
        if db is not None:
            for geofence in await geofences.list_geofences(db, active_only=True):
                self.set_geofence(geofence)
            for mission in await missions.list_missions(db, MissionStatus.ACTIVE):
                self.set_mission(mission)

        async def tracks() -> None:
            async for batch in bus.subscribe(TRACKS_TOPIC):
                if isinstance(batch, TrackBatch):
                    for event in self.process(batch.tracks, clock()):
                        await bus.publish(EVENTS_TOPIC, event)

        async def fences() -> None:
            async for message in bus.subscribe(GEOFENCES_TOPIC):
                if isinstance(message, GeofenceChange):
                    if message.change == "delete":
                        self.remove_geofence(message.geofence.id)
                    else:
                        self.set_geofence(message.geofence)

        async def mission_changes() -> None:
            async for message in bus.subscribe(MISSIONS_TOPIC):
                if isinstance(message, MissionChange):
                    if message.change == "delete":
                        self.remove_mission(message.mission.id)
                    else:
                        self.set_mission(message.mission)

        async with asyncio.TaskGroup() as group:
            group.create_task(tracks())
            group.create_task(fences())
            group.create_task(mission_changes())


def _event(
    type_: EventType,
    severity: Severity,
    now: datetime,
    track: Track,
    message: str,
    mission_id: str | None = None,
    geofence_id: str | None = None,
) -> Event:
    return Event(
        ts=now,
        type=type_,
        severity=severity,
        message=message,
        track_id=track.id,
        mission_id=mission_id,
        geofence_id=geofence_id,
        lat=track.lat,
        lon=track.lon,
    )
