"""Send a synthetic camera feed to the panel, without YOLO or a video file.

    python -m c2_client.demo --seconds 120

A "drone camera" hovers near Gençlik Park in central Ankara looking north-east; three objects move
across its image. Their pixel boxes go through the same GeoProjector and TrackMapper as a real
tracker's output would.
"""

import argparse
import logging
import math
import time

from c2_client import C2Client, CameraPose, Detection, GeoProjector, TrackMapper
from c2_client.client import DEFAULT_URL


def fake_detections(t: float, width: int, height: int) -> list[Detection]:
    objects = []
    for i, (speed, label) in enumerate([(0.015, "car"), (0.003, "person"), (0.01, "truck")]):
        phase = (t * speed + i / 3) % 1.0
        x = width * (0.1 + 0.8 * phase)
        y = height * (0.55 + 0.25 * math.sin(2 * math.pi * phase + i))
        objects.append(Detection(track_id=i + 1, bbox=(x - 20, y - 40, x + 20, y), label=label))
    return objects


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--api-key", default="dev-ingest-key")
    parser.add_argument("--source", default="demo-cam")
    parser.add_argument("--seconds", type=float, default=120)
    parser.add_argument("--fps", type=float, default=5)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    pose = CameraPose(
        lat=39.9355, lon=32.847, height_m=300, heading_deg=45, pitch_deg=50, hfov_deg=70
    )
    projector = GeoProjector(pose)
    mapper = TrackMapper(projector)
    sensor = {
        "id": args.source,
        "name": "Demo drone camera",
        "lat": pose.lat,
        "lon": pose.lon,
        "alt_m": pose.height_m,
        "heading_deg": pose.heading_deg,
        "footprint": projector.footprint(),
    }

    start = time.monotonic()
    with C2Client(args.source, url=args.url, api_key=args.api_key) as client:
        while (t := time.monotonic() - start) < args.seconds:
            detections = fake_detections(t, pose.width_px, pose.height_px)
            client.send_tracks(mapper.to_tracks(detections), sensor=sensor)
            time.sleep(1 / args.fps)
        logging.info("Sent %d batches (%d dropped)", client.sent, client.dropped)


if __name__ == "__main__":
    main()
