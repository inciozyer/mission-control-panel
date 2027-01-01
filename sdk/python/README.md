# c2-client

Feed the output of a camera tracker (for example YOLO + Kalman) into the Mission Control Panel.

- `GeoProjector`: from a pixel to latitude/longitude, given the camera position, height,
  heading, pitch and field of view (flat ground, pinhole camera)
- `TrackMapper`: from tracker output (id + bounding box) to Track schema v1, with heading and
  speed estimated from ground movement
- `C2Client`: sends batches to `/ws/ingest` from a background thread, never blocks the video
  loop, reconnects on its own

```bash
pip install -e sdk/python
python -m c2_client.demo          # synthetic camera feed, no YOLO needed
```

```python
from c2_client import C2Client, CameraPose, Detection, GeoProjector, TrackMapper

pose = CameraPose(
    lat=39.9355,
    lon=32.847,
    height_m=300,
    heading_deg=45,
    pitch_deg=50,
    hfov_deg=70,
    width_px=1280,
    height_px=720,
)
projector = GeoProjector(pose)
mapper = TrackMapper(projector)
sensor = {
    "id": "cam-1",
    "name": "Drone camera",
    "lat": pose.lat,
    "lon": pose.lon,
    "alt_m": pose.height_m,
    "heading_deg": pose.heading_deg,
    "footprint": projector.footprint(),
}

with C2Client("cam-1", url="ws://localhost:8000/ws/ingest", api_key="dev-ingest-key") as c2:
    for frame in video:
        tracks = tracker.update(detector(frame))  # your code
        detections = [Detection(t.id, t.bbox, t.label) for t in tracks]
        c2.send_tracks(mapper.to_tracks(detections), sensor=sensor)
```

The server prefixes every id with the source (`cam-1-7`), so several cameras can number their
tracks from 1. Camera tracks disappear from the map two minutes after their last update.
