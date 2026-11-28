"""Collector for street / road geometry from the HK CSDI / Lands Dept map API.

The CSDI Map API (https://mapapi.hkmapservice.gov.hk/) provides WMS/WFS
and REST endpoints for government map layers. The full list of available
layers is documented at https://portal.csdi.gov.hk/csdi-webpage/apilist.

For stage 1, this collector queries the CSDI REST API for nearby map
features around a given point. It returns GeoJSON-like dicts that the
junction analysis layer can consume.
"""

import logging
from typing import Any

from traffic_plan.config import settings
from traffic_plan.data.base import BaseCollector
from traffic_plan.data.http import get_json

logger = logging.getLogger(__name__)


class MapRoadsCollector(BaseCollector):
    """Fetches road/street geometry from the HK government map API."""

    source_name = "map_roads"

    async def fetch(self, **kwargs: Any) -> list[dict[str, Any]]:
        """Fetch map features near a point.

        Kwargs:
            lat: latitude (default: central HK 22.3193)
            lon: longitude (default: 114.1694)
            radius: search radius in meters (default: 500)

        Returns a list of GeoJSON-like dicts. If the CSDI endpoint is
        unavailable or the layer path has not been configured, returns
        an empty list and logs a warning.
        """
        lat = kwargs.get("lat", 22.3193)
        lon = kwargs.get("lon", 114.1694)
        radius = kwargs.get("radius", 500)

        # The CSDI Map API exposes a query endpoint. The exact layer
        # path for road network features may vary; this uses the
        # documented REST query pattern.
        url = f"{settings.map_api_base}rest/query"
        params = {
            "geometry": f"{lon},{lat}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "outSR": "4326",
            "distance": str(radius),
            "units": "meters",
            "f": "json",
        }
        try:
            data = await get_json(url, **params)
        except Exception as exc:
            logger.warning(
                "CSDI Map API fetch failed (%s). Returning empty list. "
                "See https://portal.csdi.gov.hk/csdi-webpage/apilist for "
                "available layers.",
                exc,
            )
            return []

        features = data.get("features", [])
        return [
            {
                "geometry": feat.get("geometry", {}),
                "attributes": feat.get("attributes", {}),
            }
            for feat in features
        ]
