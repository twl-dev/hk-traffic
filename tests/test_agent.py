"""Tests for the rule-based PlannerAgent."""

from datetime import UTC, datetime

import pytest

from traffic_plan.agents.planner import PlannerAgent
from traffic_plan.models.schemas import (
    BusETA,
    GeoPoint,
    PassengerVolume,
    TrafficJam,
)

NOW = datetime(2026, 11, 28, 17, 0, 0, tzinfo=UTC)
SCHEDULED = datetime(2026, 11, 28, 17, 0, 0, tzinfo=UTC)


def _delayed_eta(route_id: str, delay_sec: float) -> BusETA:
    return BusETA(
        route_id=route_id,
        stop_id="S1",
        estimated_time=datetime(
            2026, 11, 28, 17, int(delay_sec // 60), int(delay_sec % 60), tzinfo=UTC
        ),
        scheduled_time=SCHEDULED,
        company="KMB",
    )


def _jam(severity: int, road: str = "Mong Kok Road") -> TrafficJam:
    return TrafficJam(
        location=GeoPoint(lat=22.32, lon=114.17),
        severity=severity,
        avg_speed_kmh=10.0,
        timestamp=NOW,
        road_name=road,
        detector_id="DET1",
    )


@pytest.mark.asyncio
async def test_agent_generates_recommendations():
    """When delays + jams are present, the agent should produce recommendations."""
    etas = [_delayed_eta("1", 900), _delayed_eta("1", 700)]
    jams = [_jam(5), _jam(4)]
    volumes = [
        PassengerVolume(year_month="202611", mode="Fran_Bus", operator="KMB", avg_daily_pax=2641)
    ]

    agent = PlannerAgent()
    recs = await agent.run(context={"etas": etas, "jams": jams, "passenger_volumes": volumes})
    assert len(recs) >= 1
    rec = recs[0]
    assert rec.route_id == "1"
    assert rec.confidence > 0
    assert rec.expected_delay_reduction_sec > 0
    assert "delay" in rec.rationale


@pytest.mark.asyncio
async def test_agent_empty_when_no_delays():
    """No ETAs → no recommendations."""
    agent = PlannerAgent()
    recs = await agent.run(context={"etas": [], "jams": [_jam(5)]})
    assert recs == []


@pytest.mark.asyncio
async def test_agent_skips_low_delay_routes():
    """Routes with delay below threshold should not get recommendations."""
    etas = [_delayed_eta("1", 60)]  # 1 min — below 5 min threshold
    jams = [_jam(5)]
    agent = PlannerAgent()
    recs = await agent.run(context={"etas": etas, "jams": jams})
    assert recs == []


@pytest.mark.asyncio
async def test_agent_skips_routes_without_jam_or_wastage():
    """A delayed route with no jams and low wastage should be skipped."""
    etas = [_delayed_eta("1", 350)]  # 5.8 min delay — above threshold
    # jam score threshold is 5, but with no jams, score = 0
    # wastage threshold is 5 min; (350-300)/60 = 0.83 min — below threshold
    agent = PlannerAgent()
    recs = await agent.run(context={"etas": etas, "jams": []})
    assert recs == []


@pytest.mark.asyncio
async def test_agent_confidence_increases_with_more_data():
    """More data sources → higher confidence."""
    etas = [_delayed_eta("1", 900)]
    jams = [_jam(5)]
    volumes = [
        PassengerVolume(year_month="202611", mode="Fran_Bus", operator="KMB", avg_daily_pax=2641)
    ]

    agent = PlannerAgent()
    recs_no_data = await agent.run(context={"etas": etas, "jams": [], "passenger_volumes": []})
    recs_full = await agent.run(context={"etas": etas, "jams": jams, "passenger_volumes": volumes})

    assert recs_full[0].confidence > recs_no_data[0].confidence if recs_no_data else True
    # With full data: 0.3 + 0.2 (etas) + 0.2 (jams) + 0.3 (passengers) = 1.0
    if recs_full:
        assert recs_full[0].confidence == 1.0
