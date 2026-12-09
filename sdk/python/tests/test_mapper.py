from datetime import UTC, datetime, timedelta

import pytest

from c2_client.geo import CameraPose, GeoProjector
from c2_client.mapper import Detection, TrackMapper

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def mapper(smoothing: float = 1.0) -> TrackMapper:
    pose = CameraPose(lat=39.92, lon=32.85, height_m=100, heading_deg=0, pitch_deg=90)
    return TrackMapper(GeoProjector(pose), smoothing=smoothing)


def box(x: float, y: float) -> tuple[float, float, float, float]:
    return (x - 10, y - 30, x + 10, y)


def test_detection_becomes_a_schema_v1_track() -> None:
    track = mapper().to_track(Detection(5, box(640, 360), "car"), T0)

    assert track is not None
    assert track["id"] == "5"
    assert track["kind"] == "target"
    assert track["callsign"] == "CAR-5"
    assert track["lat"] == pytest.approx(39.92)
    assert track["speed_mps"] == 0
    assert mapper().to_track(Detection(1, box(1, 1), "drone"), T0)["kind"] == "uav"


def test_heading_and_speed_come_from_ground_movement() -> None:
    m = mapper()
    m.to_track(Detection(1, box(640, 360)), T0)
    # Moving up in a north-up nadir image means moving north.
    moved = m.to_track(Detection(1, box(640, 260)), T0 + timedelta(seconds=2))

    assert moved["heading_deg"] == pytest.approx(0, abs=0.5)
    metres = (moved["lat"] - 39.92) * 111_195
    assert moved["speed_mps"] == pytest.approx(metres / 2, rel=0.02)


def test_smoothing_damps_jitter() -> None:
    m = mapper(smoothing=0.3)
    m.to_track(Detection(1, box(640, 360)), T0)
    m.to_track(Detection(1, box(640, 340)), T0 + timedelta(seconds=1))
    jitter = m.to_track(Detection(1, box(641, 340)), T0 + timedelta(seconds=2))
    assert jitter["heading_deg"] == pytest.approx(0, abs=1)


def test_points_beyond_the_horizon_are_skipped() -> None:
    pose = CameraPose(lat=39.92, lon=32.85, height_m=100, pitch_deg=5)
    m = TrackMapper(GeoProjector(pose))
    tracks = m.to_tracks([Detection(1, box(640, 20)), Detection(2, box(640, 719))], T0)
    assert [t["id"] for t in tracks] == ["2"]
