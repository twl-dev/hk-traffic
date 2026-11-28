"""Collector for real-time road / traffic conditions.

Pulls from two Transport Department feeds:
  - Traffic detector raw data (XML) — per-detector speed/volume/occupancy.
  - Special traffic news (XML) — incident alerts.

Detector geo-info (road name, lat/lon) is joined from a static CSV.
"""

import csv
import io
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any

from traffic_plan.config import settings
from traffic_plan.data.base import BaseCollector
from traffic_plan.data.http import get_text, get_xml
from traffic_plan.models.schemas import GeoPoint, SegmentSpeed, TrafficIncident, TrafficJam


def _severity_from_speed(speed: float) -> int:
    """Derive a 1-5 severity from speed (km/h). Lower speed → higher severity."""
    if speed < 10:
        return 5
    if speed < 20:
        return 4
    if speed < 30:
        return 3
    if speed < 50:
        return 2
    return 1


def parse_detector_info_csv(csv_text: str) -> dict[str, dict]:
    """Parse the detector locations CSV into a lookup by detector_id.

    Returns {detector_id: {road_en, lat, lon, direction, district}}.
    """
    reader = csv.DictReader(io.StringIO(csv_text), delimiter=",")
    # Strip BOM from the first header key if present (the TD CSV ships with one)
    lookup: dict[str, dict] = {}
    for row in reader:
        det_id = (row.get("AID_ID_Number") or row.get("\ufeffAID_ID_Number") or "").strip()
        if not det_id:
            continue
        try:
            lat = float(row["Latitude"])
            lon = float(row["Longitude"])
        except (ValueError, KeyError):
            continue
        lookup[det_id] = {
            "road_name": row.get("Road_EN", "").strip(),
            "lat": lat,
            "lon": lon,
            "direction": row.get("Direction", "").strip(),
            "district": row.get("District", "").strip(),
        }
    return lookup


def parse_traffic_speed_xml(root: ET.Element, detector_info: dict[str, dict]) -> list[TrafficJam]:
    """Parse the raw traffic detector XML into TrafficJam models.

    The XML structure is:
      <raw_speed_volume_list>
        <date>YYYY-MM-DD</date>
        <periods><period>
          <period_from>HH:MM:SS</period_from>
          <period_to>HH:MM:SS</period_to>
          <detectors><detector>
            <detector_id>AID01101</detector_id>
            <direction>South East</direction>
            <lanes><lane><speed>86</speed>...</lane></lanes>
          </detector></detectors>
        </period></periods>
      </raw_speed_volume_list>

    We take the first period's data and average lane speeds per detector.
    """
    date_str = root.findtext("date", "")
    period = root.find(".//period")
    if period is None:
        return []
    time_str = period.findtext("period_from", "")
    timestamp_str = f"{date_str}T{time_str}+08:00" if date_str and time_str else ""
    try:
        timestamp = datetime.fromisoformat(timestamp_str)
    except ValueError:
        timestamp = datetime.now(UTC)

    jams: list[TrafficJam] = []
    for detector in root.findall(".//detector"):
        det_id = detector.findtext("detector_id", "")
        if not det_id:
            continue
        info = detector_info.get(det_id, {})
        # average speed across lanes
        speeds = []
        for lane in detector.findall(".//lane"):
            valid = lane.findtext("valid", "N")
            if valid != "Y":
                continue
            try:
                speeds.append(float(lane.findtext("speed", "0")))
            except ValueError:
                continue
        if not speeds:
            continue
        avg_speed = sum(speeds) / len(speeds)
        jams.append(
            TrafficJam(
                location=GeoPoint(lat=info.get("lat", 0.0), lon=info.get("lon", 0.0)),
                severity=_severity_from_speed(avg_speed),
                avg_speed_kmh=avg_speed,
                timestamp=timestamp,
                road_name=info.get("road_name", ""),
                detector_id=det_id,
            )
        )
    return jams


def parse_segment_speed_xml(root: ET.Element) -> list[SegmentSpeed]:
    """Parse processed road segment speeds XML into SegmentSpeed models.

    The XML structure is:
      <segment_speed_list>
        <date>YYYY-MM-DD</date>
        <time>HH:MM:SS</time>
        <segments>
          <segment>
            <segment_id>103495</segment_id>
            <speed>73.5</speed>
            <valid>Y</valid>
          </segment>
        </segments>
      </segment_speed_list>
    """
    date_str = root.findtext("date", "")
    time_str = root.findtext("time", "")
    timestamp_str = f"{date_str}T{time_str}+08:00" if date_str and time_str else ""
    try:
        timestamp = datetime.fromisoformat(timestamp_str)
    except ValueError:
        timestamp = datetime.now(UTC)

    segments: list[SegmentSpeed] = []
    for seg in root.findall(".//segment"):
        seg_id = seg.findtext("segment_id", "")
        if not seg_id:
            continue
        try:
            speed = float(seg.findtext("speed", "0"))
        except ValueError:
            continue
        valid = seg.findtext("valid", "N") == "Y"
        segments.append(
            SegmentSpeed(
                segment_id=seg_id,
                speed_kmh=speed,
                valid=valid,
                timestamp=timestamp,
            )
        )
    return segments


def parse_traffic_news_xml(root: ET.Element) -> list[TrafficIncident]:
    """Parse special traffic news XML into TrafficIncident models.

    The XML structure is:
      <list>
        <message>
          <INCIDENT_NUMBER>IN-26-08706</INCIDENT_NUMBER>
          <INCIDENT_HEADING_EN>Road Incident</INCIDENT_HEADING_EN>
          <INCIDENT_DETAIL_EN>Heavy Traffic...</INCIDENT_DETAIL_EN>
          <INCIDENT_LOCATION_EN>Mong Kok Road</INCIDENT_LOCATION_EN>
          <CurrentStatus>2</CurrentStatus>
          <ReferenceDate>2026-11-28</ReferenceDate>
          <AnnouncementDate>2026-11-28</AnnouncementDate>
          <AnnouncementTime>16:30:00</AnnouncementTime>
        </message>
      </list>
    """
    incidents: list[TrafficIncident] = []
    for msg in root.findall(".//message"):
        ref_date = msg.findtext("ReferenceDate", "")
        ann_date = msg.findtext("AnnouncementDate", "")
        ann_time = msg.findtext("AnnouncementTime", "")
        date_str = ann_date or ref_date
        reported_at = None
        if date_str and ann_time:
            try:
                reported_at = datetime.fromisoformat(f"{date_str}T{ann_time}+08:00")
            except ValueError:
                pass

        incidents.append(
            TrafficIncident(
                incident_number=msg.findtext("INCIDENT_NUMBER", ""),
                status=msg.findtext("CurrentStatus", ""),
                heading_en=msg.findtext("INCIDENT_HEADING_EN", ""),
                detail_en=msg.findtext("INCIDENT_DETAIL_EN", ""),
                location_en=msg.findtext("INCIDENT_LOCATION_EN", ""),
                reported_at=reported_at,
            )
        )
    return incidents


class TrafficCollector(BaseCollector):
    """Fetches real-time traffic speed data and incident alerts."""

    source_name = "traffic"

    async def fetch_speeds(self) -> list[TrafficJam]:
        """Fetch current road speeds from traffic detectors (detector-level)."""
        xml_root = await get_xml(settings.traffic_detector_raw_url)
        csv_text = await get_text(settings.traffic_detector_info_url)
        detector_info = parse_detector_info_csv(csv_text)
        return parse_traffic_speed_xml(xml_root, detector_info)

    async def fetch_segment_speeds(self) -> list[SegmentSpeed]:
        """Fetch current road segment speeds (processed, mapped to road network).

        Updated every 2 minutes. Segment IDs can be joined to road geometry
        via the CSDI portal or the road network dataset.
        """
        xml_root = await get_xml(settings.traffic_segment_speed_url)
        return parse_segment_speed_xml(xml_root)

    async def fetch_incidents(self) -> list[TrafficIncident]:
        """Fetch current special traffic news incidents."""
        xml_root = await get_xml(settings.traffic_news_url)
        return parse_traffic_news_xml(xml_root)

    async def fetch(self, **kwargs: Any) -> list[TrafficJam | TrafficIncident | SegmentSpeed]:
        """Fetch speeds, segment speeds, and incidents. Returns a combined list."""
        results: list[TrafficJam | TrafficIncident | SegmentSpeed] = []
        results.extend(await self.fetch_speeds())
        results.extend(await self.fetch_segment_speeds())
        results.extend(await self.fetch_incidents())
        return results
