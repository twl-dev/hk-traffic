"""FastAPI entrypoint for the traffic-plan API."""

from typing import Any

from fastapi import FastAPI, Query
from pydantic import BaseModel

from traffic_plan.agents.planner import PlannerAgent
from traffic_plan.data.bus_eta import BusETACollector
from traffic_plan.data.passenger_volume import PassengerVolumeCollector
from traffic_plan.data.road_network import RoadNetworkCollector
from traffic_plan.data.route_fare import RouteFareCollector
from traffic_plan.data.traffic import TrafficCollector
from traffic_plan.models.schemas import Recommendation

app = FastAPI(
    title="traffic-plan",
    description="Smart HK bus route analysis and planning API.",
    version="0.1.0",
)


class AnalyzeRequest(BaseModel):
    stop_id: str | None = None
    route_id: str | None = None  # filter recommendations to a route
    operator: str | None = None  # filter passenger volume by operator


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/traffic/speeds")
async def traffic_speeds() -> list[dict[str, Any]]:
    """Current road speeds from traffic detectors."""
    collector = TrafficCollector()
    jams = await collector.fetch_speeds()
    return [j.model_dump(mode="json") for j in jams]


@app.get("/traffic/incidents")
async def traffic_incidents() -> list[dict[str, Any]]:
    """Current special traffic news incidents."""
    collector = TrafficCollector()
    incidents = await collector.fetch_incidents()
    return [i.model_dump(mode="json") for i in incidents]


@app.get("/bus/eta/{stop_id}")
async def bus_eta(stop_id: str, company: str | None = Query(None)) -> list[dict[str, Any]]:
    """Real-time bus ETA for a stop."""
    collector = BusETACollector()
    etas = await collector.fetch(stop_id=stop_id, company=company)
    return [e.model_dump(mode="json") for e in etas]


@app.get("/passenger-volume")
async def passenger_volume(operator: str | None = Query(None)) -> list[dict[str, Any]]:
    """Monthly passenger volume by operator (Table 2.1S)."""
    collector = PassengerVolumeCollector()
    volumes = await collector.fetch(operator=operator)
    return [v.model_dump() for v in volumes]


@app.get("/traffic/segment-speeds")
async def traffic_segment_speeds() -> list[dict[str, Any]]:
    """Processed road segment speeds (mapped to the road network)."""
    collector = TrafficCollector()
    segments = await collector.fetch_segment_speeds()
    return [s.model_dump(mode="json") for s in segments]


@app.get("/routes-fares")
async def routes_fares(company: str | None = Query(None)) -> list[dict[str, Any]]:
    """Consolidated bus routes with fares (KMB, CTB, NLB by default).

    Pass ``company`` as a comma-separated list to filter, e.g. ``?company=kmb,ctb``.
    """
    collector = RouteFareCollector()
    companies = set(company.split(",")) if company else None
    routes = await collector.fetch(companies=companies)
    return [r.model_dump(mode="json") for r in routes]


@app.get("/road-network/speed-limits")
async def road_network_speed_limits() -> list[dict[str, Any]]:
    """Road speed limit segments from the Road Network v2 dataset."""
    collector = RoadNetworkCollector()
    segments = await collector.fetch_speed_limits()
    return [s.model_dump(mode="json") for s in segments]


@app.get("/road-network/bus-lanes")
async def road_network_bus_lanes() -> list[dict[str, Any]]:
    """Bus-only lane segments from the Road Network v2 dataset."""
    collector = RoadNetworkCollector()
    segments = await collector.fetch_bus_lanes()
    return [s.model_dump(mode="json") for s in segments]


@app.post("/analyze", response_model=list[Recommendation])
async def analyze(request: AnalyzeRequest) -> list[Recommendation]:
    """Run the planner agent to produce route recommendations.

    Collects traffic speeds, bus ETAs (if stop_id provided), and
    passenger volumes, feeds them into the PlannerAgent, and returns
    evidence-backed recommendations.
    """
    traffic = TrafficCollector()
    jams = await traffic.fetch_speeds()

    etas = []
    if request.stop_id:
        eta_collector = BusETACollector()
        etas = await eta_collector.fetch(stop_id=request.stop_id)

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

    if request.route_id:
        recommendations = [r for r in recommendations if r.route_id == request.route_id]

    return recommendations
