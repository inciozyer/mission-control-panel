"""Client SDK for feeding external tracker output into the Mission Control Panel.

    from c2_client import C2Client, CameraPose, GeoProjector, TrackMapper

See README.md for a complete example.
"""

from c2_client.client import C2Client
from c2_client.geo import CameraPose, GeoProjector
from c2_client.mapper import Detection, TrackMapper

__all__ = ["C2Client", "CameraPose", "Detection", "GeoProjector", "TrackMapper"]
