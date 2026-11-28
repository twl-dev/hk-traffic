"""Collector for bus route and stop information (KMB + Citybus)."""

from typing import Any

from traffic_plan.config import settings
from traffic_plan.data.base import BaseCollector
from traffic_plan.data.http import get_json
from traffic_plan.models.schemas import BusRoute, BusStop, GeoPoint

_BOUND_MAP = {"O": 1, "I": 2}  # KMB bound → direction int


def parse_kmb_routes(routes_data: dict, route_stops_data: dict, stops_data: dict) -> list[BusRoute]:
    """Parse KMB route, route-stop, and stop JSON into BusRoute models.

    All three arguments are the raw JSON dicts returned by the KMB API:
      - routes_data:   GET /route/
      - route_stops_data: GET /route-stop
      - stops_data:    GET /stop/
    """
    stop_lookup: dict[str, BusStop] = {}
    for s in stops_data.get("data", []):
        stop_lookup[s["stop"]] = BusStop(
            stop_id=s["stop"],
            name=s.get("name_en", ""),
            location=GeoPoint(lat=float(s["lat"]), lon=float(s["long"])),
            sequence=0,  # set per-route below
            company="KMB",
        )

    # group route-stops by (route, bound, service_type)
    rs_lookup: dict[tuple[str, str, str], list[dict]] = {}
    for rs in route_stops_data.get("data", []):
        key = (rs["route"], rs["bound"], rs["service_type"])
        rs_lookup.setdefault(key, []).append(rs)

    routes: list[BusRoute] = []
    for r in routes_data.get("data", []):
        key = (r["route"], r["bound"], r["service_type"])
        stop_entries = sorted(rs_lookup.get(key, []), key=lambda x: int(x["seq"]))
        stops: list[BusStop] = []
        for se in stop_entries:
            base = stop_lookup.get(se["stop"])
            if base is None:
                continue
            stops.append(base.model_copy(update={"sequence": int(se["seq"])}))
        routes.append(
            BusRoute(
                route_id=r["route"],
                company="KMB",
                direction=_BOUND_MAP.get(r["bound"], 0),
                service_type=r["service_type"],
                orig_en=r.get("orig_en", ""),
                dest_en=r.get("dest_en", ""),
                stops=stops,
            )
        )
    return routes


def parse_citybus_routes(route_list_data: dict) -> list[BusRoute]:
    """Parse Citybus route list JSON into BusRoute models (without stops).

    Stops are fetched per-route via a separate API call; this function
    only handles the top-level route list from GET /route/CTB.
    """
    routes: list[BusRoute] = []
    for r in route_list_data.get("data", []):
        # CTB route list doesn't include direction; default to outbound.
        # Per-direction stop fetching is done in fetch().
        routes.append(
            BusRoute(
                route_id=r["route"],
                company="CTB",
                direction=1,  # placeholder; refined when stops are fetched
                orig_en=r.get("orig_en", ""),
                dest_en=r.get("dest_en", ""),
            )
        )
    return routes


def parse_citybus_route_stops(direction_data: dict, route_id: str, direction: int) -> list[BusStop]:
    """Parse a single Citybus direction's stop list into BusStop models.

    direction_data is the JSON from GET /route/CTB/{route}/{direction}.
    """
    stops: list[BusStop] = []
    for s in direction_data.get("data", []):
        lat = s.get("lat")
        lon = s.get("long")
        location = (
            GeoPoint(lat=float(lat), lon=float(lon))
            if lat is not None and lon is not None
            else GeoPoint(lat=0.0, lon=0.0)
        )
        stops.append(
            BusStop(
                stop_id=s.get("stop", ""),
                name=s.get("name_en", ""),
                location=location,
                sequence=int(s.get("seq", 0)),
                company="CTB",
            )
        )
    stops.sort(key=lambda x: x.sequence)
    return stops


class BusRouteCollector(BaseCollector):
    """Fetches bus routes and stops from KMB and Citybus open data APIs."""

    source_name = "bus_routes"

    async def fetch(self, **kwargs: Any) -> list[BusRoute]:
        """Fetch all KMB and Citybus routes with embedded stops.

        KMB stops are fetched in bulk (one call for all stops, one for all route-stops).
        Citybus stops are fetched per-route-direction (two calls per route).
        For stage 1, Citybus stop-fetching is limited to the first N routes
        via the ``citybus_limit`` kwarg (default 50) to keep request volume sane.
        """
        citybus_limit = kwargs.get("citybus_limit", 50)

        # --- KMB ---
        kmb_routes_data = await get_json(f"{settings.kmb_api_base}/route/")
        kmb_route_stops_data = await get_json(f"{settings.kmb_api_base}/route-stop")
        kmb_stops_data = await get_json(f"{settings.kmb_api_base}/stop/")
        routes = parse_kmb_routes(kmb_routes_data, kmb_route_stops_data, kmb_stops_data)

        # --- Citybus ---
        ctb_route_list = await get_json(f"{settings.citybus_api_base}/route/CTB")
        ctb_routes = parse_citybus_routes(ctb_route_list)
        for r in ctb_routes[:citybus_limit]:
            for direction in ("O", "I"):
                dir_int = _BOUND_MAP.get(direction, 0)
                try:
                    dir_data = await get_json(
                        f"{settings.citybus_api_base}/route/CTB/{r.route_id}/{direction}"
                    )
                except Exception:
                    continue
                stops = parse_citybus_route_stops(dir_data, r.route_id, dir_int)
                if stops:
                    routes.append(r.model_copy(update={"direction": dir_int, "stops": stops}))
        return routes
