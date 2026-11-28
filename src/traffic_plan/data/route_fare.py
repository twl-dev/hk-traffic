"""Collector for consolidated bus routes, stops, and fares.

Source: HK Bus Crawling project — aggregates KMB, CTB, NLB, GMB, MTR
routes with fares, stops, and frequencies into a single JSON file.
  https://github.com/hkbus/hk-bus-crawling
  https://hkbus.github.io/hk-bus-crawling/routeFareList.min.json

This complements the operator-specific ETA APIs (bus_routes.py, bus_eta.py)
by adding fare data and NLB coverage that the individual APIs don't provide.
"""

from typing import Any

from traffic_plan.config import settings
from traffic_plan.data.base import BaseCollector
from traffic_plan.data.http import get_json
from traffic_plan.models.schemas import BusRoute, BusStop, GeoPoint

# Companies to include by default (user requested KMB, LWB, CTB, NWFB, NLB)
_DEFAULT_COMPANIES = {"kmb", "ctb", "nlb"}

_BOUND_MAP = {"O": 1, "I": 2}  # outbound / inbound


def _company_display(co: str) -> str:
    """Map internal company codes to display names."""
    mapping = {"kmb": "KMB", "ctb": "CTB", "nlb": "NLB", "nwfb": "NWFB", "lwb": "LWB"}
    return mapping.get(co, co.upper())


def parse_route_fare_json(data: dict, companies: set[str] | None = None) -> list[BusRoute]:
    """Parse the consolidated route+fare JSON into BusRoute models.

    The JSON has top-level keys: routeList, stopList, holidays, etc.
    Each routeList entry is keyed by "route+direction+orig+dest" and
    contains: co, bound, dest, fares, faresHoliday, stops, freq, etc.
    """
    if companies is None:
        companies = _DEFAULT_COMPANIES

    stop_list = data.get("stopList", {})
    routes: list[BusRoute] = []

    for _key, route_data in data.get("routeList", {}).items():
        route_companies = route_data.get("co", [])
        # Include if any of the route's companies are in the filter
        if not any(co in companies for co in route_companies):
            continue

        # Use the first matching company as the primary
        primary_co = next((co for co in route_companies if co in companies), "")
        company = _company_display(primary_co)

        # Parse direction from bound
        bounds = route_data.get("bound", {})
        bound = bounds.get(primary_co, "O")
        direction = _BOUND_MAP.get(bound, 1)

        # Parse fares
        fares_raw = route_data.get("fares") or []
        fares: list[float] = []
        for f in fares_raw:
            try:
                fares.append(float(f))
            except (ValueError, TypeError):
                continue

        # Parse stops
        stops_raw = route_data.get("stops", {})
        stop_ids = stops_raw.get(primary_co, [])
        bus_stops: list[BusStop] = []
        for seq, stop_id in enumerate(stop_ids, start=1):
            stop_info = stop_list.get(stop_id, {})
            location = stop_info.get("location", {})
            lat = location.get("lat", 0.0)
            lon = location.get("lng", 0.0)
            name = stop_info.get("name", {}).get("en", "")
            bus_stops.append(
                BusStop(
                    stop_id=stop_id,
                    name=name,
                    location=GeoPoint(lat=float(lat), lon=float(lon)),
                    sequence=seq,
                    company=company,
                )
            )

        # Route ID: extract from the route_data
        route_id = route_data.get("route", "")
        if not route_id:
            # Fallback: try to extract from the key
            route_id = _key.split("+")[0] if "+" in _key else _key

        routes.append(
            BusRoute(
                route_id=route_id,
                company=company,
                direction=direction,
                orig_en=route_data.get("orig", {}).get("en", ""),
                dest_en=route_data.get("dest", {}).get("en", ""),
                fares=fares,
                stops=bus_stops,
            )
        )

    return routes


class RouteFareCollector(BaseCollector):
    """Fetches consolidated bus routes with fares from HK Bus Crawling.

    Covers KMB, CTB, NLB by default. Pass ``companies`` kwarg to include
    others (e.g. companies={"kmb", "ctb", "nlb", "gmb"}).
    """

    source_name = "route_fare"

    async def fetch(self, **kwargs: Any) -> list[BusRoute]:
        """Fetch routes with fares. Optional ``companies`` kwarg filters operators."""
        companies = kwargs.get("companies")
        company_set = set(companies) if companies else _DEFAULT_COMPANIES
        data = await get_json(settings.route_fare_url)
        return parse_route_fare_json(data, company_set)
