import pytest

from app.core.geo import bearing_deg, destination, distance_m

KIZILAY = (39.9208, 32.8541)


def test_distance_between_ankara_and_istanbul_is_about_350_km() -> None:
    assert distance_m(*KIZILAY, 41.0082, 28.9784) == pytest.approx(350_000, rel=0.02)


@pytest.mark.parametrize(("bearing", "expected"), [(0, 0), (90, 90), (180, 180), (270, 270)])
def test_destination_then_bearing_round_trip(bearing: float, expected: float) -> None:
    lat, lon = destination(*KIZILAY, bearing, 1_000)

    assert distance_m(*KIZILAY, lat, lon) == pytest.approx(1_000, rel=1e-6)
    assert bearing_deg(*KIZILAY, lat, lon) == pytest.approx(expected, abs=0.1)
