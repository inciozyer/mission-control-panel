"""From image pixels to map coordinates.

A tracker works in pixels; the map needs latitude/longitude. ``GeoProjector`` intersects the
camera ray through a pixel with flat ground, given where the camera is and where it points:

- position: latitude, longitude, height above the ground (m)
- heading: compass direction the camera looks at (deg, clockwise from north)
- pitch: angle below the horizon (deg; 90 = straight down / nadir)
- horizontal field of view (deg) and the image size in pixels

Assumptions: pinhole camera without lens distortion, no roll, flat ground. Good enough for a
drone at a few hundred metres over flat terrain; a DEM or a calibrated camera model would be
the next step for accuracy.
"""

import math
from dataclasses import dataclass

EARTH_RADIUS_M = 6_371_000.0


@dataclass(frozen=True)
class CameraPose:
    lat: float
    lon: float
    height_m: float
    heading_deg: float = 0.0
    pitch_deg: float = 90.0
    hfov_deg: float = 70.0
    width_px: int = 1280
    height_px: int = 720


def offset_latlon(lat: float, lon: float, north_m: float, east_m: float) -> tuple[float, float]:
    """Move a point by metres north/east (local flat-earth approximation)."""
    d_lat = math.degrees(north_m / EARTH_RADIUS_M)
    d_lon = math.degrees(east_m / (EARTH_RADIUS_M * math.cos(math.radians(lat))))
    return lat + d_lat, lon + d_lon


class GeoProjector:
    def __init__(self, pose: CameraPose, max_range_m: float = 5_000.0) -> None:
        if pose.height_m <= 0:
            raise ValueError("Camera height above ground must be positive")
        self.pose = pose
        self.max_range_m = max_range_m
        self._tan_h = math.tan(math.radians(pose.hfov_deg) / 2)
        self._tan_v = self._tan_h * pose.height_px / pose.width_px

    def ground_offset(self, u: float, v: float) -> tuple[float, float] | None:
        """(north_m, east_m) from the camera to the ground point seen at pixel (u, v)."""
        p = self.pose
        x = (u - p.width_px / 2) / (p.width_px / 2) * self._tan_h  # right
        y = (v - p.height_px / 2) / (p.height_px / 2) * self._tan_v  # down in the image
        pitch = math.radians(p.pitch_deg)
        # Ray in a horizontal frame: forward (camera heading), right, up.
        forward = math.cos(pitch) - y * math.sin(pitch)
        up = -math.sin(pitch) - y * math.cos(pitch)
        if up >= -1e-6:
            return None  # at or above the horizon: the ray never reaches the ground
        t = p.height_m / -up
        fwd_m, right_m = t * forward, t * x
        if math.hypot(fwd_m, right_m) > self.max_range_m:
            return None
        heading = math.radians(p.heading_deg)
        north = fwd_m * math.cos(heading) - right_m * math.sin(heading)
        east = fwd_m * math.sin(heading) + right_m * math.cos(heading)
        return north, east

    def pixel_to_latlon(self, u: float, v: float) -> tuple[float, float] | None:
        offset = self.ground_offset(u, v)
        if offset is None:
            return None
        return offset_latlon(self.pose.lat, self.pose.lon, *offset)

    def footprint(self) -> list[tuple[float, float]] | None:
        """Ground corners seen by the camera, or None when the view reaches the horizon."""
        p = self.pose
        corners = [(0, p.height_px), (p.width_px, p.height_px), (p.width_px, 0), (0, 0)]
        points = [self.pixel_to_latlon(u, v) for u, v in corners]
        if any(point is None for point in points):
            return None
        return [(round(lat, 6), round(lon, 6)) for lat, lon in points]  # type: ignore[misc]
