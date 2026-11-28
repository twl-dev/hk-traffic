"""Pydantic schemas for routes, stops, delays, traffic jams, and incidents."""

from datetime import datetime

from pydantic import BaseModel


class GeoPoint(BaseModel):
    lat: float
    lon: float


class BusStop(BaseModel):
    stop_id: str
    name: str
    location: GeoPoint
    sequence: int  # order along the route
    company: str = ""  # KMB / CTB — stop IDs are not unique across operators


class BusRoute(BaseModel):
    route_id: str  # e.g. "1", "1A", "101"
    company: str  # KMB or CTB
    direction: int  # 1 = outbound, 2 = inbound
    service_type: str = "1"
    orig_en: str = ""
    dest_en: str = ""
    fares: list[float] = []  # fare per stop sequence (HKD)
    stops: list[BusStop] = []


class BusETA(BaseModel):
    route_id: str
    stop_id: str
    estimated_time: datetime
    scheduled_time: datetime | None = None  # None when only GPS ETA is available
    company: str = ""
    remark: str = ""  # e.g. "Scheduled Bus", " " (real-time)

    @property
    def delay_seconds(self) -> float | None:
        """Delay in seconds. Returns None if no scheduled time is available."""
        if self.scheduled_time is None:
            return None
        return (self.estimated_time - self.scheduled_time).total_seconds()


class TrafficJam(BaseModel):
    location: GeoPoint
    severity: int  # 1-5, derived from speed
    avg_speed_kmh: float
    timestamp: datetime
    road_name: str = ""
    detector_id: str = ""


class SegmentSpeed(BaseModel):
    """Speed of a road network segment (processed data, mapped to the road network).

    Unlike TrafficJam (detector-level), this gives speed along a road corridor
    segment. Segment IDs can be joined to road geometry via the CSDI portal.
    """

    segment_id: str
    speed_kmh: float
    valid: bool
    timestamp: datetime


class TrafficIncident(BaseModel):
    """A special traffic news item from the Transport Department."""

    incident_number: str
    status: str = ""  # e.g. "Update", "New"
    heading_en: str = ""
    detail_en: str = ""
    location_en: str = ""
    reported_at: datetime | None = None


class Junction(BaseModel):
    """A key road junction identified as a congestion hotspot."""

    junction_id: str
    location: GeoPoint
    roads: list[str]  # road names meeting at this junction


class Recommendation(BaseModel):
    """An AI-agent-produced recommendation for route adjustment."""

    route_id: str
    summary: str
    rationale: str
    expected_delay_reduction_sec: float
    confidence: float  # 0.0-1.0


class PassengerVolume(BaseModel):
    """Average daily passenger journeys by operator (monthly, in thousands)."""

    year_month: str  # e.g. "201301"
    mode: str  # "Fran_Bus", "Railways", "Ferries", etc.
    operator: str  # "KMB", "CTB", "MTRC", etc.
    avg_daily_pax: float  # in thousands


class SpeedLimitSegment(BaseModel):
    """A road segment with its legal speed limit (from Road Network v2 dataset)."""

    speed_limit_kmh: int
    coordinates: list[GeoPoint]  # ordered points along the segment


class BusLaneSegment(BaseModel):
    """A bus-only lane segment with its time restrictions."""

    time_restriction: str  # e.g. "0700-1000"
    coordinates: list[GeoPoint]
