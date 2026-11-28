"""MCP server exposing traffic-plan collectors and planner as tools.

Each tool instantiates its collector per-call (matching the pattern in
api/main.py), awaits the result, and returns serialized dicts via
model_dump(mode="json"). No shared state or lifespan management is needed.

Run locally (stdio, for MCP-compatible agents):
    uv run traffic-plan-mcp

Run via MCP Inspector (interactive testing):
    uv run mcp dev src/traffic_plan/mcp/server.py --with-editable .

Run over HTTP (for remote clients):
    uv run traffic-plan-mcp  # then set transport in your config
"""

import logging
from typing import Any

from mcp.server import MCPServer

from traffic_plan.agents.planner import PlannerAgent
from traffic_plan.data.bus_eta import BusETACollector
from traffic_plan.data.passenger_volume import PassengerVolumeCollector
from traffic_plan.data.road_network import RoadNetworkCollector
from traffic_plan.data.route_fare import RouteFareCollector
from traffic_plan.data.traffic import TrafficCollector

logger = logging.getLogger(__name__)

mcp = MCPServer("traffic-plan")


# ---------------------------------------------------------------------------
# Traffic tools
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_traffic_speeds() -> list[dict[str, Any]]:
    """Current road speeds from HK traffic detectors.

    Returns per-detector data: average speed (km/h), severity (1-5),
    road name, and GPS coordinates. Updated every ~1 minute.
    """
    collector = TrafficCollector()
    jams = await collector.fetch_speeds()
    return [j.model_dump(mode="json") for j in jams]


@mcp.tool()
async def get_segment_speeds() -> list[dict[str, Any]]:
    """Processed road segment speeds along HK road corridors.

    Returns segment_id, speed (km/h), validity flag, and timestamp.
    Updated every ~2 minutes. Segment IDs map to road geometry.
    """
    collector = TrafficCollector()
    segments = await collector.fetch_segment_speeds()
    return [s.model_dump(mode="json") for s in segments]


@mcp.tool()
async def get_traffic_incidents() -> list[dict[str, Any]]:
    """Active special traffic news and incidents in Hong Kong.

    Returns incident number, status, heading, detail text,
    location, and report timestamp.
    """
    collector = TrafficCollector()
    incidents = await collector.fetch_incidents()
    return [i.model_dump(mode="json") for i in incidents]


# ---------------------------------------------------------------------------
# Bus tools
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_bus_eta(stop_id: str, company: str | None = None) -> list[dict[str, Any]]:
    """Real-time bus arrival estimates for a specific stop.

    Args:
        stop_id: The bus stop identifier. KMB uses 16-char hex strings;
            Citybus uses numeric IDs like '001075'.
        company: Optional filter: "KMB" or "CTB". If omitted, fetches
            from both operators.

    Returns route_id, estimated_time, scheduled_time, delay info,
    and company for each upcoming bus at the stop.
    """
    collector = BusETACollector()
    etas = await collector.fetch(stop_id=stop_id, company=company)
    return [e.model_dump(mode="json") for e in etas]


@mcp.tool()
async def get_routes(company: str | None = None) -> list[dict[str, Any]]:
    """Consolidated bus routes with fares and stops (KMB, CTB, NLB).

    Args:
        company: Optional comma-separated operator codes to filter,
            e.g. "kmb" or "kmb,ctb". If omitted, returns all default
            operators (kmb, ctb, nlb).

    Returns route_id, company, direction, origin, destination, fares,
    and full stop list with coordinates for each route.
    """
    collector = RouteFareCollector()
    companies = set(company.split(",")) if company else None
    routes = await collector.fetch(companies=companies)
    return [r.model_dump(mode="json") for r in routes]


@mcp.tool()
async def search_routes(
    origin: str | None = None, destination: str | None = None
) -> list[dict[str, Any]]:
    """Search for bus routes by origin and/or destination name.

    Fetches all routes and filters by case-insensitive substring match
    on the origin and/or destination English names. Use this to answer
    "how do I get from X to Y?" queries.

    Args:
        origin: Substring to match against route origin name (case-insensitive).
        destination: Substring to match against route destination name
            (case-insensitive).

    Returns a compact list of matching routes with: route_id, company,
    direction, orig_en, dest_en, fares, and num_stops.
    """
    collector = RouteFareCollector()
    routes = await collector.fetch()

    results: list[dict[str, Any]] = []
    for r in routes:
        orig_match = origin is None or origin.lower() in r.orig_en.lower()
        dest_match = destination is None or destination.lower() in r.dest_en.lower()
        if orig_match and dest_match:
            results.append(
                {
                    "route_id": r.route_id,
                    "company": r.company,
                    "direction": r.direction,
                    "orig_en": r.orig_en,
                    "dest_en": r.dest_en,
                    "fares": r.fares,
                    "num_stops": len(r.stops),
                }
            )
    return results


# ---------------------------------------------------------------------------
# Passenger volume
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_passenger_volume(operator: str | None = None) -> list[dict[str, Any]]:
    """Monthly average daily passenger journeys by operator.

    Args:
        operator: Optional operator code to filter (e.g. "KMB", "CTB").
            If omitted, returns all operators.

    Returns year_month, mode, operator, and avg_daily_pax (in thousands).
    """
    collector = PassengerVolumeCollector()
    volumes = await collector.fetch(operator=operator)
    return [v.model_dump() for v in volumes]


# ---------------------------------------------------------------------------
# Road network reference
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_speed_limits() -> list[dict[str, Any]]:
    """Road speed limit segments from the HK Road Network v2 dataset.

    Returns legal speed limits (km/h) with coordinate geometry for
    each road segment. Static reference data (~4383 segments).
    """
    collector = RoadNetworkCollector()
    segments = await collector.fetch_speed_limits()
    return [s.model_dump(mode="json") for s in segments]


@mcp.tool()
async def get_bus_lanes() -> list[dict[str, Any]]:
    """Bus-only lane segments with time restrictions in Hong Kong.

    Returns time_restriction (e.g. "0700-1000") and coordinate geometry
    for each bus lane segment. Static reference data (~254 segments).
    """
    collector = RoadNetworkCollector()
    segments = await collector.fetch_bus_lanes()
    return [s.model_dump(mode="json") for s in segments]


# ---------------------------------------------------------------------------
# Analysis / planner
# ---------------------------------------------------------------------------


@mcp.tool()
async def analyze(stop_id: str | None = None, route_id: str | None = None) -> list[dict[str, Any]]:
    """Run the planner agent to produce route adjustment recommendations.

    Collects live traffic speeds, bus ETAs (if stop_id provided), and
    passenger volumes, feeds them into the PlannerAgent, and returns
    evidence-backed recommendations for route/schedule adjustments.

    Args:
        stop_id: Optional bus stop ID. When provided, ETAs are collected
            for that stop and used in the analysis. Without a stop_id,
            no ETAs are collected and the planner returns an empty list
            (it requires delayed ETAs to generate recommendations).
        route_id: Optional route ID to filter recommendations to a
            single route.

    Returns route_id, summary, rationale, expected_delay_reduction_sec,
    and confidence (0.0-1.0) for each recommendation.
    """
    traffic = TrafficCollector()
    jams = await traffic.fetch_speeds()

    etas = []
    if stop_id:
        eta_collector = BusETACollector()
        etas = await eta_collector.fetch(stop_id=stop_id)

    pv_collector = PassengerVolumeCollector()
    passenger_volumes = await pv_collector.fetch()

    agent = PlannerAgent()
    recommendations = await agent.run(
        context={
            "etas": etas,
            "jams": jams,
            "passenger_volumes": passenger_volumes,
        }
    )

    if route_id:
        recommendations = [r for r in recommendations if r.route_id == route_id]

    return [r.model_dump(mode="json") for r in recommendations]


def main() -> None:
    """Entry point for the traffic-plan-mcp console script."""
    mcp.run()


if __name__ == "__main__":
    main()
