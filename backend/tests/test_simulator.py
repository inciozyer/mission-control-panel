import random
from datetime import UTC, datetime

import pytest

from app.core.geo import distance_m
from app.schemas.track import Affiliation, TrackKind
from app.services.simulator import PatrolEntity, Scenario, Simulator, WanderEntity, load_scenario

FIXED_TIME = datetime(2026, 1, 1, tzinfo=UTC)


def _simulator(*entities: PatrolEntity | WanderEntity) -> Simulator:
    return Simulator(
        Scenario(name="test", entities=list(entities)),
        rng=random.Random(1),
        clock=lambda: FIXED_TIME,
    )


def _patrol(**overrides: object) -> PatrolEntity:
    data = {
        "id": "uav-test",
        "kind": TrackKind.UAV,
        "affiliation": Affiliation.FRIEND,
        "callsign": "TEST-1",
        "speed_mps": 10,
        "behavior": "patrol",
        "waypoints": [(39.90, 32.85), (39.91, 32.85)],  # about 1.1 km due north
    }
    return PatrolEntity.model_validate(data | overrides)


def test_bundled_scenario_loads() -> None:
    scenario = load_scenario("ankara_demo")

    kinds = {entity.kind for entity in scenario.entities}
    assert kinds == {TrackKind.UAV, TrackKind.UNIT, TrackKind.TARGET}
    assert len({entity.id for entity in scenario.entities}) == len(scenario.entities)


def test_patrol_moves_towards_next_waypoint_at_its_speed() -> None:
    sim = _simulator(_patrol())

    [track] = sim.step(dt=10)

    assert track.heading_deg == pytest.approx(0, abs=0.5)
    travelled = distance_m(39.90, 32.85, track.lat, track.lon)
    assert travelled == pytest.approx(100, rel=0.06)  # 10 m/s * 10 s, with speed jitter
    assert track.timestamp == FIXED_TIME


def test_patrol_without_loop_turns_back_at_the_last_waypoint() -> None:
    sim = _simulator(_patrol(loop=False, speed_mps=100))

    for _ in range(13):  # ~1.1 km at ~100 m/s: passes the second waypoint
        [track] = sim.step(dt=1)

    assert track.heading_deg == pytest.approx(180, abs=0.5)


def test_wanderer_stays_near_its_area() -> None:
    wanderer = WanderEntity(
        id="tgt-test",
        kind=TrackKind.TARGET,
        affiliation=Affiliation.HOSTILE,
        callsign="T-TEST",
        speed_mps=5,
        behavior="wander",
        origin=(39.95, 32.80),
        radius_m=500,
    )
    sim = _simulator(wanderer)

    for _ in range(2_000):
        [track] = sim.step(dt=1)
        assert distance_m(39.95, 32.80, track.lat, track.lon) < 500 + 2 * 5 * 1.05


def test_same_seed_gives_same_tracks() -> None:
    scenario = load_scenario("ankara_demo")
    runs = [
        Simulator(scenario, rng=random.Random(7), clock=lambda: FIXED_TIME).step(1)
        for _ in range(2)
    ]

    assert runs[0] == runs[1]


def test_dropout_hides_entity_but_keeps_it_moving() -> None:
    sim = _simulator(_patrol(dropout={"every_s": 10, "duration_s": 3, "offset_s": 5}))

    visible = [bool(sim.step(dt=1)) for _ in range(20)]

    # elapsed 1..20 s: hidden while (t - 5) % 10 < 3, i.e. t = 5-7 and 15-17.
    hidden_at = [t for t, shown in enumerate(visible, start=1) if not shown]
    assert hidden_at == [5, 6, 7, 15, 16, 17]
