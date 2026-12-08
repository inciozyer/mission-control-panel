from datetime import UTC, datetime

from app.schemas.event import EventType, Severity
from app.schemas.geofence import Geofence
from app.schemas.mission import Mission, MissionStatus
from app.schemas.track import Affiliation, Track, TrackKind
from app.services.zone_monitor import ZoneMonitor

T0 = datetime(2026, 1, 1, tzinfo=UTC)
SQUARE = [(39.99, 32.74), (39.99, 32.78), (40.01, 32.78), (40.01, 32.74)]
INSIDE = (40.0, 32.76)
OUTSIDE = (39.95, 32.76)


def track(
    position: tuple[float, float],
    affiliation: Affiliation = Affiliation.HOSTILE,
    id_: str = "tgt-1",
    kind: TrackKind = TrackKind.TARGET,
) -> Track:
    return Track(
        id=id_,
        kind=kind,
        affiliation=affiliation,
        callsign=id_.upper(),
        lat=position[0],
        lon=position[1],
        heading_deg=0,
        speed_mps=5,
        timestamp=T0,
    )


def fence(active: bool = True, polygon: list[tuple[float, float]] = SQUARE) -> Geofence:
    return Geofence(
        id="gf-1", name="R-1", polygon=polygon, active=active, created_by="admin", created_at=T0
    )


def mission(status: MissionStatus = MissionStatus.ACTIVE, asset: str | None = "uav-1") -> Mission:
    return Mission(
        id="m-1",
        name="Recon",
        description="",
        status=status,
        asset_track_id=asset,
        route=[INSIDE, (40.0, 32.77)],
        zone=SQUARE,
        created_by="operator",
        reviewed_by="commander",
        review_note=None,
        created_at=T0,
        updated_at=T0,
    )


def run(monitor: ZoneMonitor, *positions: Track) -> list[EventType]:
    return [e.type for p in positions for e in monitor.process([p], T0)]


def test_entering_needs_confirmation_and_hostile_is_critical() -> None:
    monitor = ZoneMonitor(confirm_updates=2)
    monitor.set_geofence(fence())

    assert run(monitor, track(OUTSIDE), track(INSIDE)) == []
    events = monitor.process([track(INSIDE)], T0)

    assert [e.type for e in events] == [EventType.GEOFENCE_ENTERED]
    assert events[0].severity == Severity.CRITICAL
    assert events[0].geofence_id == "gf-1"
    assert "R-1" in events[0].message
    assert run(monitor, track(INSIDE), track(INSIDE)) == []


def test_hovering_on_the_border_does_not_flood_the_log() -> None:
    monitor = ZoneMonitor(confirm_updates=2)
    monitor.set_geofence(fence())

    flicker = [track(INSIDE if i % 2 else OUTSIDE) for i in range(10)]

    assert run(monitor, *flicker) == []


def test_exit_is_info_and_non_hostile_entry_is_a_warning() -> None:
    monitor = ZoneMonitor(confirm_updates=1)
    monitor.set_geofence(fence())
    friend = Affiliation.FRIEND

    entered = monitor.process([track(INSIDE, friend)], T0)
    exited = monitor.process([track(OUTSIDE, friend)], T0)

    assert entered[0].severity == Severity.WARNING
    assert [e.type for e in exited] == [EventType.GEOFENCE_EXITED]
    assert exited[0].severity == Severity.INFO


def test_inactive_or_removed_geofences_are_ignored() -> None:
    monitor = ZoneMonitor(confirm_updates=1)
    monitor.set_geofence(fence(active=False))
    assert run(monitor, track(INSIDE)) == []

    monitor.set_geofence(fence())
    monitor.remove_geofence("gf-1")
    assert run(monitor, track(INSIDE)) == []
    assert monitor.geofence_ids == set()


def test_reshaped_geofence_starts_fresh() -> None:
    monitor = ZoneMonitor(confirm_updates=1)
    monitor.set_geofence(fence())
    assert run(monitor, track(INSIDE)) == [EventType.GEOFENCE_ENTERED]

    bigger = [(39.9, 32.7), (39.9, 32.8), (40.1, 32.8), (40.1, 32.7)]
    monitor.set_geofence(fence(polygon=bigger))

    assert run(monitor, track(INSIDE)) == [EventType.GEOFENCE_ENTERED]


def test_active_mission_asset_leaving_and_returning_to_its_zone() -> None:
    monitor = ZoneMonitor(confirm_updates=2)
    monitor.set_mission(mission())
    asset = {"id_": "uav-1", "kind": TrackKind.UAV, "affiliation": Affiliation.FRIEND}

    assert run(monitor, track(INSIDE, **asset), track(OUTSIDE, **asset)) == []
    left = monitor.process([track(OUTSIDE, **asset)], T0)
    assert [e.type for e in left] == [EventType.MISSION_ZONE_EXIT]
    assert left[0].mission_id == "m-1"
    assert left[0].severity == Severity.WARNING

    back = run(monitor, track(INSIDE, **asset), track(INSIDE, **asset))
    assert back == [EventType.MISSION_ZONE_RETURN]


def test_only_active_missions_with_an_asset_are_watched() -> None:
    monitor = ZoneMonitor(confirm_updates=1)
    monitor.set_mission(mission(status=MissionStatus.APPROVED))
    monitor.set_mission(mission(asset=None))
    assert monitor.mission_ids == set()

    monitor.set_mission(mission())
    other = track(OUTSIDE, id_="uav-2", kind=TrackKind.UAV, affiliation=Affiliation.FRIEND)
    assert run(monitor, other) == []

    monitor.set_mission(mission(status=MissionStatus.COMPLETED))
    assert monitor.mission_ids == set()
