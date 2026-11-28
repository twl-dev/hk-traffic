"""Tests for the MCP server tools.

Uses the in-memory Client(mcp) pattern from the MCP SDK.
Collector methods are mocked to avoid hitting live APIs.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from mcp import Client

from traffic_plan.mcp.server import mcp
from traffic_plan.models.schemas import (
    BusETA,
    BusLaneSegment,
    BusRoute,
    GeoPoint,
    PassengerVolume,
    Recommendation,
    SegmentSpeed,
    SpeedLimitSegment,
    TrafficIncident,
    TrafficJam,
)

NOW = datetime(2026, 11, 28, 17, 0, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Tool registration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_server_exposes_expected_tools():
    """The server should list all 10 tools."""
    async with Client(mcp) as client:
        result = await client.list_tools()
    tool_names = {t.name for t in result.tools}
    expected = {
        "get_traffic_speeds",
        "get_segment_speeds",
        "get_traffic_incidents",
        "get_bus_eta",
        "get_routes",
        "search_routes",
        "get_passenger_volume",
        "get_speed_limits",
        "get_bus_lanes",
        "analyze",
    }
    assert tool_names == expected


# ---------------------------------------------------------------------------
# Traffic tools (mocked collectors)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_traffic_speeds():
    """get_traffic_speeds returns serialized TrafficJam dicts."""
    jams = [
        TrafficJam(
            location=GeoPoint(lat=22.32, lon=114.17),
            severity=4,
            avg_speed_kmh=15.0,
            timestamp=NOW,
            road_name="Mong Kok Road",
            detector_id="DET1",
        )
    ]
    with patch("traffic_plan.mcp.server.TrafficCollector") as MockCollector:
        MockCollector.return_value.fetch_speeds = AsyncMock(return_value=jams)
        async with Client(mcp) as client:
            result = await client.call_tool("get_traffic_speeds", {})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["road_name"] == "Mong Kok Road"
    assert data[0]["severity"] == 4


@pytest.mark.asyncio
async def test_get_segment_speeds():
    segments = [SegmentSpeed(segment_id="103495", speed_kmh=73.5, valid=True, timestamp=NOW)]
    with patch("traffic_plan.mcp.server.TrafficCollector") as MockCollector:
        MockCollector.return_value.fetch_segment_speeds = AsyncMock(return_value=segments)
        async with Client(mcp) as client:
            result = await client.call_tool("get_segment_speeds", {})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["segment_id"] == "103495"


@pytest.mark.asyncio
async def test_get_traffic_incidents():
    incidents = [
        TrafficIncident(
            incident_number="IN-26-08706",
            heading_en="Road Incident",
            detail_en="Heavy Traffic",
            location_en="Mong Kok Road",
            status="New",
        )
    ]
    with patch("traffic_plan.mcp.server.TrafficCollector") as MockCollector:
        MockCollector.return_value.fetch_incidents = AsyncMock(return_value=incidents)
        async with Client(mcp) as client:
            result = await client.call_tool("get_traffic_incidents", {})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["incident_number"] == "IN-26-08706"


# ---------------------------------------------------------------------------
# Bus ETA tool (parameter passthrough)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_bus_eta_passes_stop_id_and_company():
    etas = [
        BusETA(
            route_id="1",
            stop_id="A1",
            estimated_time=NOW,
            company="KMB",
        )
    ]
    with patch("traffic_plan.mcp.server.BusETACollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=etas)
        async with Client(mcp) as client:
            result = await client.call_tool("get_bus_eta", {"stop_id": "A1", "company": "KMB"})
    MockCollector.return_value.fetch.assert_called_once_with(stop_id="A1", company="KMB")
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["route_id"] == "1"


# ---------------------------------------------------------------------------
# Routes tool (company filter passthrough)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_routes_passes_company_filter():
    routes = [BusRoute(route_id="1", company="KMB", direction=1, orig_en="A", dest_en="B")]
    with patch("traffic_plan.mcp.server.RouteFareCollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=routes)
        async with Client(mcp) as client:
            result = await client.call_tool("get_routes", {"company": "kmb,ctb"})
    MockCollector.return_value.fetch.assert_called_once_with(companies={"kmb", "ctb"})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["route_id"] == "1"


@pytest.mark.asyncio
async def test_get_routes_no_company_filter():
    routes: list[BusRoute] = []
    with patch("traffic_plan.mcp.server.RouteFareCollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=routes)
        async with Client(mcp) as client:
            await client.call_tool("get_routes", {})
    MockCollector.return_value.fetch.assert_called_once_with(companies=None)


# ---------------------------------------------------------------------------
# search_routes (the core value-add tool)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_search_routes_by_destination():
    routes = [
        BusRoute(
            route_id="1",
            company="KMB",
            direction=1,
            orig_en="CHUK YUEN ESTATE",
            dest_en="STAR FERRY",
            fares=[6.7],
        ),
        BusRoute(
            route_id="1",
            company="CTB",
            direction=1,
            orig_en="Central",
            dest_en="Happy Valley",
            fares=[4.2],
        ),
        BusRoute(
            route_id="2",
            company="KMB",
            direction=1,
            orig_en="STAR FERRY",
            dest_en="MONG KOK",
            fares=[5.0],
        ),
    ]
    with patch("traffic_plan.mcp.server.RouteFareCollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=routes)
        async with Client(mcp) as client:
            result = await client.call_tool("search_routes", {"destination": "star ferry"})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["route_id"] == "1"
    assert data[0]["company"] == "KMB"
    assert data[0]["dest_en"] == "STAR FERRY"


@pytest.mark.asyncio
async def test_search_routes_by_origin_and_destination():
    routes = [
        BusRoute(
            route_id="1",
            company="KMB",
            direction=1,
            orig_en="Central",
            dest_en="Happy Valley",
        ),
        BusRoute(
            route_id="2",
            company="KMB",
            direction=1,
            orig_en="Central",
            dest_en="Tsim Sha Tsui",
        ),
        BusRoute(
            route_id="3",
            company="CTB",
            direction=1,
            orig_en="Admiralty",
            dest_en="Happy Valley",
        ),
    ]
    with patch("traffic_plan.mcp.server.RouteFareCollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=routes)
        async with Client(mcp) as client:
            result = await client.call_tool(
                "search_routes",
                {"origin": "central", "destination": "happy"},
            )
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["route_id"] == "1"


@pytest.mark.asyncio
async def test_search_routes_no_matches():
    routes = [
        BusRoute(route_id="1", company="KMB", direction=1, orig_en="A", dest_en="B"),
    ]
    with patch("traffic_plan.mcp.server.RouteFareCollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=routes)
        async with Client(mcp) as client:
            result = await client.call_tool("search_routes", {"destination": "nowhere"})
    data = result.structured_content["result"]
    assert data == []


@pytest.mark.asyncio
async def test_search_routes_no_filters_returns_all():
    routes = [
        BusRoute(route_id="1", company="KMB", direction=1, orig_en="A", dest_en="B"),
        BusRoute(route_id="2", company="CTB", direction=1, orig_en="C", dest_en="D"),
    ]
    with patch("traffic_plan.mcp.server.RouteFareCollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=routes)
        async with Client(mcp) as client:
            result = await client.call_tool("search_routes", {})
    data = result.structured_content["result"]
    assert len(data) == 2


# ---------------------------------------------------------------------------
# Passenger volume
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_passenger_volume():
    volumes = [
        PassengerVolume(
            year_month="202611",
            mode="Fran_Bus",
            operator="KMB",
            avg_daily_pax=2641.0,
        )
    ]
    with patch("traffic_plan.mcp.server.PassengerVolumeCollector") as MockCollector:
        MockCollector.return_value.fetch = AsyncMock(return_value=volumes)
        async with Client(mcp) as client:
            result = await client.call_tool("get_passenger_volume", {"operator": "KMB"})
    MockCollector.return_value.fetch.assert_called_once_with(operator="KMB")
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["operator"] == "KMB"


# ---------------------------------------------------------------------------
# Road network
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_speed_limits():
    segments = [
        SpeedLimitSegment(
            speed_limit_kmh=70,
            coordinates=[GeoPoint(lat=22.47, lon=114.00)],
        )
    ]
    with patch("traffic_plan.mcp.server.RoadNetworkCollector") as MockCollector:
        MockCollector.return_value.fetch_speed_limits = AsyncMock(return_value=segments)
        async with Client(mcp) as client:
            result = await client.call_tool("get_speed_limits", {})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["speed_limit_kmh"] == 70


@pytest.mark.asyncio
async def test_get_bus_lanes():
    segments = [
        BusLaneSegment(
            time_restriction="0700-1000",
            coordinates=[GeoPoint(lat=22.32, lon=114.17)],
        )
    ]
    with patch("traffic_plan.mcp.server.RoadNetworkCollector") as MockCollector:
        MockCollector.return_value.fetch_bus_lanes = AsyncMock(return_value=segments)
        async with Client(mcp) as client:
            result = await client.call_tool("get_bus_lanes", {})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["time_restriction"] == "0700-1000"


# ---------------------------------------------------------------------------
# Analyze tool (orchestration)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_analyze_without_stop_id():
    """Analyze without stop_id collects no ETAs and returns empty list."""
    jams = [
        TrafficJam(
            location=GeoPoint(lat=22.32, lon=114.17),
            severity=5,
            avg_speed_kmh=10.0,
            timestamp=NOW,
            road_name="Mong Kok Road",
            detector_id="DET1",
        )
    ]
    volumes = [
        PassengerVolume(
            year_month="202611",
            mode="Fran_Bus",
            operator="KMB",
            avg_daily_pax=2641.0,
        )
    ]
    with (
        patch("traffic_plan.mcp.server.TrafficCollector") as MockTraffic,
        patch("traffic_plan.mcp.server.BusETACollector") as MockETA,
        patch("traffic_plan.mcp.server.PassengerVolumeCollector") as MockPV,
        patch("traffic_plan.mcp.server.PlannerAgent") as MockAgent,
    ):
        MockTraffic.return_value.fetch_speeds = AsyncMock(return_value=jams)
        MockPV.return_value.fetch = AsyncMock(return_value=volumes)
        MockAgent.return_value.run = AsyncMock(return_value=[])
        async with Client(mcp) as client:
            result = await client.call_tool("analyze", {})
    data = result.structured_content["result"]
    assert data == []
    MockETA.return_value.fetch.assert_not_called()


@pytest.mark.asyncio
async def test_analyze_with_stop_id_returns_recommendations():
    jams = [
        TrafficJam(
            location=GeoPoint(lat=22.32, lon=114.17),
            severity=5,
            avg_speed_kmh=10.0,
            timestamp=NOW,
            road_name="Mong Kok Road",
            detector_id="DET1",
        )
    ]
    etas = [
        BusETA(
            route_id="1",
            stop_id="A1",
            estimated_time=NOW,
            scheduled_time=NOW,
            company="KMB",
        )
    ]
    volumes = [
        PassengerVolume(
            year_month="202611",
            mode="Fran_Bus",
            operator="KMB",
            avg_daily_pax=2641.0,
        )
    ]
    recs = [
        Recommendation(
            route_id="1",
            summary="Reroute near Mong Kok Road",
            rationale="avg delay 900s; jam score 10",
            expected_delay_reduction_sec=360.0,
            confidence=0.8,
        )
    ]
    with (
        patch("traffic_plan.mcp.server.TrafficCollector") as MockTraffic,
        patch("traffic_plan.mcp.server.BusETACollector") as MockETA,
        patch("traffic_plan.mcp.server.PassengerVolumeCollector") as MockPV,
        patch("traffic_plan.mcp.server.PlannerAgent") as MockAgent,
    ):
        MockTraffic.return_value.fetch_speeds = AsyncMock(return_value=jams)
        MockETA.return_value.fetch = AsyncMock(return_value=etas)
        MockPV.return_value.fetch = AsyncMock(return_value=volumes)
        MockAgent.return_value.run = AsyncMock(return_value=recs)
        async with Client(mcp) as client:
            result = await client.call_tool("analyze", {"stop_id": "A1"})
    data = result.structured_content["result"]
    assert len(data) == 1
    assert data[0]["route_id"] == "1"
    assert data[0]["confidence"] == 0.8
    MockAgent.return_value.run.assert_called_once()
    call_kwargs = MockAgent.return_value.run.call_args
    context = call_kwargs.args[0] if call_kwargs.args else call_kwargs.kwargs["context"]
    assert context["etas"] == etas
    assert context["jams"] == jams
    assert context["passenger_volumes"] == volumes
