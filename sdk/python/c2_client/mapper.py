"""Turns tracker output (id + bounding box per frame) into Track schema v1 messages."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from c2_client.geo import EARTH_RADIUS_M, GeoProjector

# Classes that fly; everything else seen from above is treated as a ground target.
AIRBORNE = {
    "drone",
    "airplane",
    "aeroplane",
    "plane",
    "bird",
    "helicopter",
    "uav",
    "ucak",
    "helikopter",  # Turkish labels used by drone-nesne-takibi
}


@dataclass(frozen=True)
class Detection:
    """One tracked object in one frame. ``bbox`` is (x1, y1, x2, y2) in pixels."""

    track_id: int | str
    bbox: tuple[float, float, float, float]
    label: str = "object"
    confidence: float | None = None


def _distance_bearing(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    north = (lat2 - lat1) * EARTH_RADIUS_M
    east = (lon2 - lon1) * EARTH_RADIUS_M * math.cos((lat1 + lat2) / 2)
    return math.hypot(north, east), math.degrees(math.atan2(east, north)) % 360


class TrackMapper:
    """Projects detections to the ground and estimates heading and speed between frames.

    The point of a box that touches the ground is its bottom centre; heading and speed come
    from the movement of that point, smoothed so pixel jitter does not make the arrow spin.
    """

    def __init__(
        self, projector: GeoProjector, affiliation: str = "unknown", smoothing: float = 0.3
    ) -> None:
        self.projector = projector
        self.affiliation = affiliation
        self.smoothing = smoothing
        self._last: dict[str, tuple[tuple[float, float], datetime, float, float]] = {}

    def to_track(self, detection: Detection, now: datetime | None = None) -> dict | None:
        now = now or datetime.now(UTC)
        x1, _, x2, y2 = detection.bbox
        position = self.projector.pixel_to_latlon((x1 + x2) / 2, y2)
        if position is None:
            return None
        track_id = str(detection.track_id)
        heading, speed = 0.0, 0.0
        if track_id in self._last:
            last_pos, last_time, last_heading, last_speed = self._last[track_id]
            dt = (now - last_time).total_seconds()
            heading, speed = last_heading, last_speed
            if dt > 0:
                dist, bearing = _distance_bearing(last_pos, position)
                a = self.smoothing
                speed = (1 - a) * last_speed + a * dist / dt
                if dist > 0.5:  # do not turn the arrow on sub-metre jitter
                    turn = ((bearing - last_heading + 540) % 360) - 180
                    heading = (last_heading + a * turn) % 360 if last_speed else bearing
        self._last[track_id] = (position, now, heading, speed)
        label = detection.label.lower()
        return {
            "id": track_id,
            "kind": "uav" if label in AIRBORNE else "target",
            "affiliation": self.affiliation,
            "callsign": f"{label[:3].upper()}-{track_id}",
            "lat": round(position[0], 7),
            "lon": round(position[1], 7),
            "heading_deg": round(heading, 1) % 360,
            "speed_mps": round(speed, 2),
            "timestamp": now.isoformat(),
        }

    def to_tracks(self, detections: list[Detection], now: datetime | None = None) -> list[dict]:
        now = now or datetime.now(UTC)
        tracks = [self.to_track(d, now) for d in detections]
        return [t for t in tracks if t is not None]
