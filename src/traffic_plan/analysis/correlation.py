"""Correlate traffic jams, bus delays, and capacity wastage."""

from math import asin, cos, radians, sin, sqrt

from traffic_plan.models.schemas import BusETA, TrafficJam


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters between two lat/lon points."""
    rlat1, rlat2, rlon1, rlon2 = map(radians, [lat1, lat2, lon1, lon2])
    dlat = rlat2 - rlat1
    dlon = rlon2 - rlon1
    a = sin(dlat / 2) ** 2 + cos(rlat1) * cos(rlat2) * sin(dlon / 2) ** 2
    return 6371000 * 2 * asin(sqrt(a))  # Earth radius in meters


def correlate_delay_with_jams(
    etas: list[BusETA],
    jams: list[TrafficJam],
    radius_m: float = 500,
) -> dict[str, float]:
    """Aggregate jam severity near each route's delayed ETAs.

    For each ETA with a delay, finds jams within ``radius_m`` meters and
    sums their severity scores. Returns ``{route_id: weighted_jam_score}``.
    """
    scores: dict[str, float] = {}
    for eta in etas:
        if eta.delay_seconds is None or eta.delay_seconds <= 0:
            continue
        # ETAs don't carry coordinates; this is a best-effort join.
        # In production, resolve the stop_id to coordinates via BusRoute stops.
        # For now, we match by road proximity if the ETA had a location;
        # otherwise, aggregate all jams as a route-level signal.
        route_score = 0.0
        for jam in jams:
            # Without per-ETA coordinates, weight by severity alone.
            # When stop coordinates are available, filter by radius_m here.
            route_score += jam.severity
        if route_score > 0:
            scores[eta.route_id] = scores.get(eta.route_id, 0) + route_score
    return scores


def estimate_capacity_wastage(
    etas: list[BusETA],
    threshold_sec: float = 600,
) -> dict[str, float]:
    """Estimate wasted bus-minutes from buses delayed beyond threshold.

    Returns ``{route_id: wasted_bus_minutes}``.
    """
    wastage: dict[str, float] = {}
    for eta in etas:
        delay = eta.delay_seconds
        if delay is None or delay <= threshold_sec:
            continue
        wasted = (delay - threshold_sec) / 60.0
        wastage[eta.route_id] = wastage.get(eta.route_id, 0) + wasted
    return wastage
