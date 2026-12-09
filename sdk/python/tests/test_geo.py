import math

import pytest

from c2_client.geo import CameraPose, GeoProjector, offset_latlon

ANKARA = (39.92, 32.85)


def projector(**kwargs: float) -> GeoProjector:
    values = {"lat": ANKARA[0], "lon": ANKARA[1], "height_m": 100.0} | kwargs
    return GeoProjector(CameraPose(**values))  # type: ignore[arg-type]


def test_nadir_image_centre_is_right_below_the_camera() -> None:
    north, east = projector(pitch_deg=90).ground_offset(640, 360)
    assert north == pytest.approx(0, abs=1e-9)
    assert east == pytest.approx(0, abs=1e-9)


def test_nadir_image_edge_matches_the_field_of_view() -> None:
    # Right edge of a 70 deg camera at 100 m: 100 * tan(35 deg) metres to the side.
    north, east = projector(pitch_deg=90, heading_deg=0).ground_offset(1280, 360)
    assert east == pytest.approx(100 * math.tan(math.radians(35)))
    assert north == pytest.approx(0, abs=1e-9)


def test_oblique_centre_ray_lands_ahead_along_the_heading() -> None:
    # Looking east, 45 deg down from 100 m: the centre hits the ground 100 m to the east.
    north, east = projector(pitch_deg=45, heading_deg=90).ground_offset(640, 360)
    assert east == pytest.approx(100)
    assert north == pytest.approx(0, abs=1e-6)


def test_lower_pixels_are_closer_to_the_camera() -> None:
    p = projector(pitch_deg=45)
    near = p.ground_offset(640, 700)[0]  # type: ignore[index]
    far = p.ground_offset(640, 20)[0]  # type: ignore[index]
    assert 0 < near < 100 < far


def test_rays_above_the_horizon_or_too_far_have_no_ground_point() -> None:
    level = projector(pitch_deg=5)
    assert level.pixel_to_latlon(640, 0) is None
    assert level.footprint() is None
    assert projector(pitch_deg=20).pixel_to_latlon(640, 300) is not None


def test_footprint_and_latlon_conversion() -> None:
    corners = projector(pitch_deg=90).footprint()
    assert corners is not None and len(corners) == 4
    lats = [c[0] for c in corners]
    assert min(lats) < ANKARA[0] < max(lats)
    lat, lon = offset_latlon(*ANKARA, north_m=1000, east_m=0)
    assert (lat - ANKARA[0]) * 111_195 == pytest.approx(1000, rel=1e-3)
    assert lon == ANKARA[1]


def test_camera_must_be_above_the_ground() -> None:
    with pytest.raises(ValueError):
        projector(height_m=0)
