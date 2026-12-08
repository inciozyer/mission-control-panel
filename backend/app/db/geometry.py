"""Conversions between (lat, lon) lists and PostGIS geometries."""

import json

from geoalchemy2 import WKTElement

from app.models.track import SRID

LatLon = tuple[float, float]


def line_wkt(points: list[LatLon]) -> WKTElement:
    coords = ", ".join(f"{lon} {lat}" for lat, lon in points)
    return WKTElement(f"LINESTRING({coords})", srid=SRID)


def polygon_wkt(points: list[LatLon]) -> WKTElement:
    ring = [*points, points[0]]  # polygons must be closed
    coords = ", ".join(f"{lon} {lat}" for lat, lon in ring)
    return WKTElement(f"POLYGON(({coords}))", srid=SRID)


def from_geojson(text: str | None, polygon: bool) -> list[LatLon] | None:
    if text is None:
        return None
    coords = json.loads(text)["coordinates"]
    if polygon:
        coords = coords[0][:-1]  # outer ring without the closing point
    return [(lat, lon) for lon, lat in coords]
