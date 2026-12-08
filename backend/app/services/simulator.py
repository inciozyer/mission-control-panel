"""Scenario-driven simulator that produces synthetic UAV, unit and target tracks.

All data is synthetic. The simulator only depends on :class:`MessageBus`, so in Phase 5 the
same pipeline can be fed by the real YOLO + Kalman tracker instead.
"""

import asyncio
import json
import logging
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import resources
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.bus import TRACKS_TOPIC, MessageBus
from app.core.geo import bearing_deg, destination, distance_m
from app.schemas.track import Affiliation, Track, TrackBatch, TrackKind

logger = logging.getLogger(__name__)

LatLon = tuple[float, float]


class Dropout(BaseModel):
    """Periodic sensor gap: the entity keeps moving but is not reported for a while."""

    every_s: float = Field(gt=0)
    duration_s: float = Field(gt=0)
    offset_s: float = Field(default=0, ge=0)

    def hidden_at(self, elapsed_s: float) -> bool:
        if elapsed_s < self.offset_s:
            return False
        return (elapsed_s - self.offset_s) % self.every_s < self.duration_s


class _EntityBase(BaseModel):
    id: str
    kind: TrackKind
    affiliation: Affiliation
    callsign: str
    speed_mps: float = Field(gt=0)
    alt_m: float = 0.0
    dropout: Dropout | None = None


class PatrolEntity(_EntityBase):
    """Follows waypoints; ``loop`` closes the route, otherwise it goes back and forth."""

    behavior: Literal["patrol"]
    waypoints: list[LatLon] = Field(min_length=2)
    loop: bool = True


class WanderEntity(_EntityBase):
    """Random walk that stays within ``radius_m`` of ``origin``."""

    behavior: Literal["wander"]
    origin: LatLon
    radius_m: float = Field(gt=0)


EntitySpec = Annotated[PatrolEntity | WanderEntity, Field(discriminator="behavior")]


class Scenario(BaseModel):
    name: str
    description: str = ""
    entities: list[EntitySpec] = Field(min_length=1)


def load_scenario(name: str) -> Scenario:
    """Load a scenario bundled in ``app/services/scenarios/<name>.json``."""
    text = resources.files("app.services.scenarios").joinpath(f"{name}.json").read_text("utf-8")
    return Scenario.model_validate(json.loads(text))


@dataclass
class _EntityState:
    spec: PatrolEntity | WanderEntity
    lat: float
    lon: float
    heading: float = 0.0
    speed: float = 0.0
    target_index: int = 1
    direction: int = 1


# How much speed varies tick to tick (fraction of nominal) and how fast wanderers turn.
_SPEED_JITTER = 0.05
_WANDER_TURN_STD_DEG = 20.0


class Simulator:
    def __init__(
        self,
        scenario: Scenario,
        rng: random.Random | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.scenario = scenario
        self._rng = rng or random.Random()
        self._clock = clock
        self._states = [self._initial_state(spec) for spec in scenario.entities]
        self._elapsed_s = 0.0

    def _initial_state(self, spec: PatrolEntity | WanderEntity) -> _EntityState:
        if isinstance(spec, PatrolEntity):
            lat, lon = spec.waypoints[0]
            heading = bearing_deg(lat, lon, *spec.waypoints[1])
        else:
            lat, lon = spec.origin
            heading = self._rng.uniform(0, 360)
        return _EntityState(spec=spec, lat=lat, lon=lon, heading=heading, speed=spec.speed_mps)

    def step(self, dt: float) -> list[Track]:
        """Advance every entity by ``dt`` seconds and return the tracks that are reported."""
        now = self._clock()
        self._elapsed_s += dt
        tracks = []
        for state in self._states:
            state.speed = state.spec.speed_mps * (1 + self._rng.uniform(-1, 1) * _SPEED_JITTER)
            if isinstance(state.spec, PatrolEntity):
                self._step_patrol(state, state.spec, state.speed * dt)
            else:
                self._step_wander(state, state.spec, state.speed * dt)
            dropout = state.spec.dropout
            if dropout is None or not dropout.hidden_at(self._elapsed_s):
                tracks.append(self._to_track(state, now))
        return tracks

    def _step_patrol(self, state: _EntityState, spec: PatrolEntity, travel: float) -> None:
        # Travel may pass through several waypoints in one tick when dt is large.
        while travel > 0:
            target = spec.waypoints[state.target_index]
            remaining = distance_m(state.lat, state.lon, *target)
            state.heading = bearing_deg(state.lat, state.lon, *target) if remaining > 0 else 0.0
            if travel < remaining:
                state.lat, state.lon = destination(state.lat, state.lon, state.heading, travel)
                return
            state.lat, state.lon = target
            travel -= remaining
            self._advance_waypoint(state, spec)

    @staticmethod
    def _advance_waypoint(state: _EntityState, spec: PatrolEntity) -> None:
        last = len(spec.waypoints) - 1
        if spec.loop:
            state.target_index = (state.target_index + 1) % len(spec.waypoints)
            return
        if not 0 <= state.target_index + state.direction <= last:
            state.direction *= -1
        state.target_index += state.direction

    def _step_wander(self, state: _EntityState, spec: WanderEntity, travel: float) -> None:
        from_origin = distance_m(*spec.origin, state.lat, state.lon)
        if from_origin > spec.radius_m:
            # Outside the area: head back towards the origin.
            state.heading = bearing_deg(state.lat, state.lon, *spec.origin)
        else:
            state.heading = (state.heading + self._rng.gauss(0, _WANDER_TURN_STD_DEG)) % 360
        state.lat, state.lon = destination(state.lat, state.lon, state.heading, travel)

    @staticmethod
    def _to_track(state: _EntityState, now: datetime) -> Track:
        spec = state.spec
        return Track(
            id=spec.id,
            kind=spec.kind,
            affiliation=spec.affiliation,
            callsign=spec.callsign,
            lat=round(state.lat, 6),
            lon=round(state.lon, 6),
            alt_m=spec.alt_m,
            heading_deg=round(state.heading, 1) % 360,
            speed_mps=round(state.speed, 2),
            timestamp=now,
        )

    async def run(self, bus: MessageBus, tick_hz: float) -> None:
        """Publish a :class:`TrackBatch` on the bus every tick until cancelled."""
        interval = 1.0 / tick_hz
        loop = asyncio.get_running_loop()
        next_tick = loop.time()
        logger.info("Simulator started: scenario=%s, %.1f Hz", self.scenario.name, tick_hz)
        while True:
            await bus.publish(TRACKS_TOPIC, TrackBatch(tracks=self.step(interval)))
            # Schedule against absolute time so ticks do not drift.
            next_tick += interval
            await asyncio.sleep(max(0.0, next_tick - loop.time()))
