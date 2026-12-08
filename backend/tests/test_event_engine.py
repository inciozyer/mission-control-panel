from datetime import UTC, datetime, timedelta

from app.core.geo import destination
from app.schemas.event import EventType, Severity
from app.schemas.track import Affiliation, Track, TrackKind
from app.services.event_engine import EventEngine, EventRules

T0 = datetime(2026, 1, 1, tzinfo=UTC)
BASE = (39.92, 32.85)


def make(id_: str, kind: TrackKind, affiliation: Affiliation, metres_east: float = 0.0) -> Track:
    lat, lon = destination(*BASE, 90, metres_east)
    return Track(
        id=id_,
        kind=kind,
        affiliation=affiliation,
        callsign=id_.upper(),
        lat=lat,
        lon=lon,
        heading_deg=0,
        speed_mps=5,
        timestamp=T0,
    )


def unit(east: float = 0) -> Track:
    return make("unit-1", TrackKind.UNIT, Affiliation.FRIEND, east)


def uav(east: float = 0) -> Track:
    return make("uav-1", TrackKind.UAV, Affiliation.FRIEND, east)


def hostile(east: float) -> Track:
    return make("tgt-1", TrackKind.TARGET, Affiliation.HOSTILE, east)


def types(events: list) -> list[EventType]:
    return [e.type for e in events]


def engine() -> EventEngine:
    return EventEngine(EventRules(lost_after_s=10, detection_range_m=2000, proximity_alert_m=1000))


def test_first_sighting_creates_track_new_events_once() -> None:
    eng = engine()

    first = eng.process([unit(), hostile(5_000)], T0)
    again = eng.process([unit(), hostile(5_000)], T0)

    assert types(first) == [EventType.TRACK_NEW, EventType.TRACK_NEW]
    assert again == []


def test_proximity_alert_is_raised_once_and_cleared_with_hysteresis() -> None:
    eng = engine()
    eng.process([unit(), hostile(5_000)], T0)

    alert = eng.process([hostile(900)], T0)
    still_close = eng.process([hostile(800)], T0)
    inside_hysteresis = eng.process([hostile(1_100)], T0)
    cleared = eng.process([hostile(1_300)], T0)

    assert types(alert) == [EventType.PROXIMITY_ALERT]
    assert alert[0].severity == Severity.CRITICAL
    assert alert[0].related_track_id == "unit-1"
    assert "0.9 km" in alert[0].message
    assert still_close == []
    assert inside_hysteresis == []
    assert types(cleared) == [EventType.PROXIMITY_CLEARED]


def test_uav_detects_target_within_sensor_range() -> None:
    eng = engine()
    eng.process([uav(), hostile(5_000)], T0)

    detected = eng.process([hostile(1_900)], T0)

    assert types(detected) == [EventType.TARGET_DETECTED]
    assert detected[0].track_id == "tgt-1"
    assert detected[0].related_track_id == "uav-1"


def test_track_lost_after_silence_and_reacquired_when_it_returns() -> None:
    eng = engine()
    eng.process([unit(), hostile(5_000)], T0)
    eng.process([unit()], T0 + timedelta(seconds=8))

    nothing_yet = eng.check_lost(T0 + timedelta(seconds=9))
    lost = eng.check_lost(T0 + timedelta(seconds=11))
    lost_again = eng.check_lost(T0 + timedelta(seconds=12))
    back = eng.process([unit(), hostile(5_000)], T0 + timedelta(seconds=13))

    assert nothing_yet == []
    assert types(lost) == [EventType.TRACK_LOST]
    assert lost[0].track_id == "tgt-1"
    assert lost_again == []
    assert types(back) == [EventType.TRACK_REACQUIRED]


def test_lost_targets_do_not_raise_proximity_alerts() -> None:
    eng = engine()
    eng.process([unit(), hostile(5_000)], T0)
    eng.process([unit()], T0 + timedelta(seconds=11))
    eng.check_lost(T0 + timedelta(seconds=11))

    events = eng.process([unit(east=4_500)], T0 + timedelta(seconds=12))

    assert events == []
