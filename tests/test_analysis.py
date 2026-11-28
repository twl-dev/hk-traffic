"""Tests for analysis correlation functions."""

from datetime import UTC, datetime

from traffic_plan.analysis.correlation import (
    correlate_delay_with_jams,
    estimate_capacity_wastage,
)
from traffic_plan.models.schemas import BusETA, GeoPoint, TrafficJam

NOW = datetime(2026, 11, 28, 17, 0, 0, tzinfo=UTC)
SCHEDULED = datetime(2026, 11, 28, 17, 0, 0, tzinfo=UTC)


def _eta(route_id: str, delay_sec: float | None, stop_id: str = "S1") -> BusETA:
    """Build a BusETA with a given delay. None means no scheduled time."""
    if delay_sec is None:
        return BusETA(
            route_id=route_id,
            stop_id=stop_id,
            estimated_time=NOW,
            scheduled_time=None,
            company="KMB",
        )
    return BusETA(
        route_id=route_id,
        stop_id=stop_id,
        estimated_time=SCHEDULED.replace(second=int(delay_sec % 60), minute=int(delay_sec // 60)),
        scheduled_time=SCHEDULED,
        company="KMB",
    )


def _jam(severity: int, road: str = "Test Road") -> TrafficJam:
    return TrafficJam(
        location=GeoPoint(lat=22.3, lon=114.1),
        severity=severity,
        avg_speed_kmh=15.0,
        timestamp=NOW,
        road_name=road,
        detector_id="DET1",
    )


def test_estimate_capacity_wastage_basic():
    etas = [_eta("1", 900), _eta("1", 700), _eta("2", 100)]
    wastage = estimate_capacity_wastage(etas, threshold_sec=600)
    # route 1: (900-600)/60 + (700-600)/60 = 5 + 1.67 = 6.67
    assert "1" in wastage
    assert abs(wastage["1"] - (5 + 100 / 60)) < 0.01
    # route 2: delay 100 < threshold → not included
    assert "2" not in wastage


def test_estimate_capacity_wastage_none_delay():
    """ETAs with no scheduled time (delay_seconds=None) must be skipped."""
    etas = [_eta("1", None), _eta("2", 900)]
    wastage = estimate_capacity_wastage(etas, threshold_sec=600)
    assert "1" not in wastage
    assert "2" in wastage


def test_estimate_capacity_wastage_empty():
    assert estimate_capacity_wastage([]) == {}


def test_correlate_delay_with_jams():
    etas = [_eta("1", 900), _eta("2", None)]
    jams = [_jam(3), _jam(4)]
    scores = correlate_delay_with_jams(etas, jams)
    # route 1 has delay > 0 → gets sum of jam severities (3+4=7)
    assert "1" in scores
    assert scores["1"] == 7
    # route 2 has no scheduled time → not included
    assert "2" not in scores


def test_correlate_delay_with_jams_none_delay():
    etas = [_eta("1", None)]
    jams = [_jam(5)]
    scores = correlate_delay_with_jams(etas, jams)
    assert scores == {}


def test_correlate_delay_with_jams_empty():
    assert correlate_delay_with_jams([], [_jam(5)]) == {}
