"""Turns the raw track stream into operational events for the event log.

Rules (all distances are great-circle metres):
- track_new / track_lost / track_reacquired: a track appears, stops updating, comes back.
- target_detected: a friendly UAV comes within sensor range of a hostile/unknown track.
- proximity_alert / proximity_cleared: a hostile/unknown track gets close to a friendly
  ground unit. Clearing needs a larger distance (hysteresis) so the log does not flicker
  when a target hovers around the threshold.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from app.bus import EVENTS_TOPIC, TRACKS_TOPIC, MessageBus
from app.core.geo import distance_m
from app.schemas.event import Event, EventType, Severity
from app.schemas.track import Affiliation, Track, TrackBatch, TrackKind


@dataclass(frozen=True)
class EventRules:
    lost_after_s: float = 10.0
    detection_range_m: float = 2_000.0
    proximity_alert_m: float = 1_500.0
    clear_factor: float = 1.2


def _is_threat(track: Track) -> bool:
    return track.kind == TrackKind.TARGET and track.affiliation != Affiliation.FRIEND


def _km(metres: float) -> str:
    return f"{metres / 1000:.1f} km"


class EventEngine:
    def __init__(self, rules: EventRules | None = None) -> None:
        self.rules = rules or EventRules()
        self._tracks: dict[str, Track] = {}
        self._last_seen: dict[str, datetime] = {}
        self._lost: set[str] = set()
        self._detections: set[tuple[str, str]] = set()
        self._proximity: set[tuple[str, str]] = set()

    def process(self, tracks: list[Track], now: datetime) -> list[Event]:
        events: list[Event] = []
        for track in tracks:
            if track.id not in self._tracks:
                events.append(
                    self._event(
                        EventType.TRACK_NEW,
                        Severity.INFO,
                        now,
                        track,
                        f"New {track.kind} track {track.callsign}",
                    )
                )
            elif track.id in self._lost:
                self._lost.discard(track.id)
                events.append(
                    self._event(
                        EventType.TRACK_REACQUIRED,
                        Severity.INFO,
                        now,
                        track,
                        f"Track {track.callsign} reacquired",
                    )
                )
            self._tracks[track.id] = track
            self._last_seen[track.id] = now

        events += self._check_pairs(now)
        return events

    def check_lost(self, now: datetime) -> list[Event]:
        events = []
        for track_id, seen in self._last_seen.items():
            if track_id in self._lost:
                continue
            if (now - seen).total_seconds() > self.rules.lost_after_s:
                self._lost.add(track_id)
                track = self._tracks[track_id]
                # Pairs with a lost track are dropped quietly; they re-trigger on reacquire.
                self._detections = {p for p in self._detections if track_id not in p}
                self._proximity = {p for p in self._proximity if track_id not in p}
                events.append(
                    self._event(
                        EventType.TRACK_LOST,
                        Severity.WARNING,
                        now,
                        track,
                        f"Track {track.callsign} lost",
                    )
                )
        return events

    def _check_pairs(self, now: datetime) -> list[Event]:
        live = [t for t in self._tracks.values() if t.id not in self._lost]
        threats = [t for t in live if _is_threat(t)]
        uavs = [t for t in live if t.kind == TrackKind.UAV and t.affiliation == Affiliation.FRIEND]
        units = [
            t for t in live if t.kind == TrackKind.UNIT and t.affiliation == Affiliation.FRIEND
        ]
        rules = self.rules
        events = []

        for threat in threats:
            for uav in uavs:
                pair = (uav.id, threat.id)
                d = distance_m(uav.lat, uav.lon, threat.lat, threat.lon)
                if pair not in self._detections and d <= rules.detection_range_m:
                    self._detections.add(pair)
                    events.append(
                        self._event(
                            EventType.TARGET_DETECTED,
                            Severity.INFO,
                            now,
                            threat,
                            f"{uav.callsign} detected {threat.affiliation} track {threat.callsign}"
                            f" at {_km(d)}",
                            related=uav,
                        )
                    )
                elif pair in self._detections and d > rules.detection_range_m * rules.clear_factor:
                    self._detections.discard(pair)

            for unit in units:
                pair = (unit.id, threat.id)
                d = distance_m(unit.lat, unit.lon, threat.lat, threat.lon)
                if pair not in self._proximity and d <= rules.proximity_alert_m:
                    self._proximity.add(pair)
                    severity = (
                        Severity.CRITICAL
                        if threat.affiliation == Affiliation.HOSTILE
                        else Severity.WARNING
                    )
                    events.append(
                        self._event(
                            EventType.PROXIMITY_ALERT,
                            severity,
                            now,
                            threat,
                            f"{threat.callsign} is {_km(d)} from {unit.callsign}",
                            related=unit,
                        )
                    )
                elif pair in self._proximity and d > rules.proximity_alert_m * rules.clear_factor:
                    self._proximity.discard(pair)
                    events.append(
                        self._event(
                            EventType.PROXIMITY_CLEARED,
                            Severity.INFO,
                            now,
                            threat,
                            f"{threat.callsign} moved away from {unit.callsign}",
                            related=unit,
                        )
                    )
        return events

    @staticmethod
    def _event(
        type_: EventType,
        severity: Severity,
        now: datetime,
        track: Track,
        message: str,
        related: Track | None = None,
    ) -> Event:
        return Event(
            ts=now,
            type=type_,
            severity=severity,
            message=message,
            track_id=track.id,
            related_track_id=related.id if related else None,
            lat=track.lat,
            lon=track.lon,
        )

    async def run(
        self,
        bus: MessageBus,
        check_interval_s: float = 1.0,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Consume track batches and publish events until cancelled."""

        async def consume() -> None:
            async for batch in bus.subscribe(TRACKS_TOPIC):
                if isinstance(batch, TrackBatch):
                    for event in self.process(batch.tracks, clock()):
                        await bus.publish(EVENTS_TOPIC, event)

        async def watch_lost() -> None:
            while True:
                await asyncio.sleep(check_interval_s)
                for event in self.check_lost(clock()):
                    await bus.publish(EVENTS_TOPIC, event)

        await asyncio.gather(consume(), watch_lost())
