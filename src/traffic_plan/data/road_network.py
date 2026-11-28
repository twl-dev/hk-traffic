"""Collector for static road network reference data (Road Network v2 dataset).

Source: Transport Department Road Network (2nd Generation)
  https://data.gov.hk/en-data/dataset/hk-td-tis_15-road-network-v2

This dataset provides spatial data in KMZ (zipped KML) format including:
  - Speed limits (4383 segments with coordinates + km/h)
  - Bus-only lanes (254 segments with time restrictions)
  - Road centerlines, intersections, turn restrictions, etc.

These are static reference files (not real-time), best fetched once and
cached. The speed limit data is useful for deriving congestion severity
by comparing actual traffic speed against the legal limit.
"""

import io
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

from traffic_plan.config import settings
from traffic_plan.data.base import BaseCollector
from traffic_plan.data.http import get_bytes
from traffic_plan.models.schemas import BusLaneSegment, GeoPoint, SpeedLimitSegment

_KML_NS = {"kml": "http://www.opengis.net/kml/2.2"}


def _parse_kmz(kmz_bytes: bytes) -> ET.Element:
    """Extract and parse the doc.kml from a KMZ (zipped KML) file."""
    with zipfile.ZipFile(io.BytesIO(kmz_bytes)) as zf:
        kml_text = zf.read("doc.kml").decode("utf-8")
    return ET.fromstring(kml_text)


def _parse_coordinates(coord_str: str) -> list[GeoPoint]:
    """Parse a KML coordinate string into GeoPoint list.

    KML coordinates are "lon,lat,alt lon,lat,alt ..." (space-separated triples).
    """
    points: list[GeoPoint] = []
    for triple in coord_str.strip().split():
        parts = triple.split(",")
        if len(parts) >= 2:
            try:
                lon = float(parts[0])
                lat = float(parts[1])
                points.append(GeoPoint(lat=lat, lon=lon))
            except ValueError:
                continue
    return points


def parse_speed_limit_kml(root: ET.Element) -> list[SpeedLimitSegment]:
    """Parse speed limit KML placemarks into SpeedLimitSegment models.

    Each placemark's <name> is like "70 km/h" and its <coordinates>
    contains the segment geometry as lon,lat,alt triples.
    """
    segments: list[SpeedLimitSegment] = []
    for pm in root.findall(".//kml:Placemark", _KML_NS):
        name = pm.findtext(".//kml:name", "", _KML_NS).strip()
        # Extract the integer speed from names like "70 km/h" or "50"
        speed_limit = 0
        for word in name.split():
            if word.isdigit():
                speed_limit = int(word)
                break
        if speed_limit == 0:
            continue
        coord_str = pm.findtext(".//kml:coordinates", "", _KML_NS)
        coords = _parse_coordinates(coord_str)
        if not coords:
            continue
        segments.append(SpeedLimitSegment(speed_limit_kmh=speed_limit, coordinates=coords))
    return segments


def parse_bus_lane_kml(root: ET.Element) -> list[BusLaneSegment]:
    """Parse bus-only lane KML placemarks into BusLaneSegment models.

    Each placemark's <name> contains the time restriction (e.g. "0700-1000").
    """
    segments: list[BusLaneSegment] = []
    for pm in root.findall(".//kml:Placemark", _KML_NS):
        name = pm.findtext(".//kml:name", "", _KML_NS).strip()
        coord_str = pm.findtext(".//kml:coordinates", "", _KML_NS)
        coords = _parse_coordinates(coord_str)
        if not coords:
            continue
        segments.append(BusLaneSegment(time_restriction=name, coordinates=coords))
    return segments


class RoadNetworkCollector(BaseCollector):
    """Fetches static road network reference data (speed limits, bus lanes).

    These are large static files — consider caching the results rather than
    fetching on every request. Speed limit KMZ is ~2.7MB, bus lane KMZ is ~41KB.
    """

    source_name = "road_network"

    async def fetch_speed_limits(self) -> list[SpeedLimitSegment]:
        """Fetch road speed limit segments from the Road Network v2 KMZ."""
        url = f"{settings.road_network_base}/{settings.speed_limit_kmz}"
        kmz_bytes = await get_bytes(url)
        root = _parse_kmz(kmz_bytes)
        return parse_speed_limit_kml(root)

    async def fetch_bus_lanes(self) -> list[BusLaneSegment]:
        """Fetch bus-only lane segments from the Road Network v2 KMZ."""
        url = f"{settings.road_network_base}/{settings.bus_only_lane_kmz}"
        kmz_bytes = await get_bytes(url)
        root = _parse_kmz(kmz_bytes)
        return parse_bus_lane_kml(root)

    async def fetch(self, **kwargs: Any) -> list[SpeedLimitSegment | BusLaneSegment]:
        """Fetch both speed limits and bus lanes. Returns a combined list."""
        results: list[SpeedLimitSegment | BusLaneSegment] = []
        results.extend(await self.fetch_speed_limits())
        results.extend(await self.fetch_bus_lanes())
        return results
