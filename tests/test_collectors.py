"""Offline unit tests for collector parse functions.

These tests use small fixtures matching the real API response shapes.
They do NOT hit the network — they test parse logic only.
"""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from traffic_plan.data.bus_eta import (
    parse_citybus_stop_eta,
    parse_kmb_stop_eta,
)
from traffic_plan.data.bus_routes import (
    parse_citybus_route_stops,
    parse_citybus_routes,
    parse_kmb_routes,
)
from traffic_plan.data.passenger_volume import parse_passenger_volume_csv
from traffic_plan.data.road_network import (
    parse_bus_lane_kml,
    parse_speed_limit_kml,
)
from traffic_plan.data.route_fare import parse_route_fare_json
from traffic_plan.data.traffic import (
    parse_detector_info_csv,
    parse_segment_speed_xml,
    parse_traffic_news_xml,
    parse_traffic_speed_xml,
)

# ---------------------------------------------------------------------------
# KMB fixtures
# ---------------------------------------------------------------------------

KMB_ROUTES = {
    "type": "RouteList",
    "data": [
        {
            "route": "1",
            "bound": "O",
            "service_type": "1",
            "orig_en": "CHUK YUEN ESTATE",
            "dest_en": "STAR FERRY",
        },
    ],
}

KMB_ROUTE_STOPS = {
    "type": "RouteStopList",
    "data": [
        {"route": "1", "bound": "O", "service_type": "1", "seq": "1", "stop": "A1"},
        {"route": "1", "bound": "O", "service_type": "1", "seq": "2", "stop": "A2"},
        {"route": "1", "bound": "O", "service_type": "1", "seq": "3", "stop": "A3"},
    ],
}

KMB_STOPS = {
    "type": "StopList",
    "data": [
        {"stop": "A1", "name_en": "Stop One", "lat": "22.1", "long": "114.1"},
        {"stop": "A2", "name_en": "Stop Two", "lat": "22.2", "long": "114.2"},
        {"stop": "A3", "name_en": "Stop Three", "lat": "22.3", "long": "114.3"},
    ],
}


def test_parse_kmb_routes():
    routes = parse_kmb_routes(KMB_ROUTES, KMB_ROUTE_STOPS, KMB_STOPS)
    assert len(routes) == 1
    r = routes[0]
    assert r.route_id == "1"
    assert r.company == "KMB"
    assert r.direction == 1  # O → 1
    assert r.service_type == "1"
    assert r.orig_en == "CHUK YUEN ESTATE"
    assert r.dest_en == "STAR FERRY"
    assert len(r.stops) == 3
    assert r.stops[0].stop_id == "A1"
    assert r.stops[0].sequence == 1
    assert r.stops[2].stop_id == "A3"
    assert r.stops[2].location.lat == 22.3


def test_parse_kmb_routes_missing_stop_skipped():
    """A route-stop referencing an unknown stop should be skipped, not crash."""
    bad_stops = {**KMB_STOPS, "data": KMB_STOPS["data"][:2]}  # drop A3
    routes = parse_kmb_routes(KMB_ROUTES, KMB_ROUTE_STOPS, bad_stops)
    assert len(routes) == 1
    assert len(routes[0].stops) == 2  # A3 skipped


# ---------------------------------------------------------------------------
# Citybus fixtures
# ---------------------------------------------------------------------------

CTB_ROUTE_LIST = {
    "type": "RouteList",
    "data": [
        {"co": "CTB", "route": "1", "orig_en": "Central", "dest_en": "Happy Valley"},
    ],
}

CTB_DIRECTION = {
    "type": "Route",
    "data": [
        {"stop": "C001", "name_en": "Central Pier", "lat": "22.28", "long": "114.16", "seq": "1"},
        {"stop": "C002", "name_en": "Admiralty", "lat": "22.28", "long": "114.17", "seq": "2"},
    ],
}


def test_parse_citybus_routes():
    routes = parse_citybus_routes(CTB_ROUTE_LIST)
    assert len(routes) == 1
    assert routes[0].route_id == "1"
    assert routes[0].company == "CTB"
    assert routes[0].orig_en == "Central"


def test_parse_citybus_route_stops():
    stops = parse_citybus_route_stops(CTB_DIRECTION, "1", 1)
    assert len(stops) == 2
    assert stops[0].stop_id == "C001"
    assert stops[0].sequence == 1
    assert stops[0].company == "CTB"
    assert stops[1].sequence == 2


# ---------------------------------------------------------------------------
# Bus ETA fixtures
# ---------------------------------------------------------------------------

KMB_STOP_ETA = {
    "type": "StopETA",
    "data": [
        {
            "co": "KMB",
            "route": "1",
            "dir": "O",
            "service_type": 1,
            "seq": 1,
            "eta_seq": 1,
            "eta": "2026-11-28T17:06:00+08:00",
            "rmk_en": "Scheduled Bus",
        },
        {
            "co": "KMB",
            "route": "1",
            "dir": "O",
            "service_type": 1,
            "seq": 1,
            "eta_seq": 2,
            "eta": "2026-11-28T17:21:00+08:00",
            "rmk_en": " ",
        },
    ],
}


def test_parse_kmb_stop_eta():
    etas = parse_kmb_stop_eta(KMB_STOP_ETA, "A1")
    assert len(etas) == 2
    # first entry: scheduled bus
    assert etas[0].company == "KMB"
    assert etas[0].route_id == "1"
    assert etas[0].remark == "Scheduled Bus"
    assert etas[0].scheduled_time is not None
    assert etas[0].delay_seconds is not None  # scheduled → delay = 0
    assert etas[0].delay_seconds == 0.0
    # second entry: real-time GPS ETA
    assert etas[1].remark == " "
    assert etas[1].scheduled_time is None
    assert etas[1].delay_seconds is None


CTB_STOP_ETA = {
    "type": "ETA",
    "data": [
        {"route": "1", "dir": "O", "eta": "2026-11-28T17:10:00+08:00", "rmk_en": ""},
    ],
}


def test_parse_citybus_stop_eta():
    etas = parse_citybus_stop_eta(CTB_STOP_ETA, "C001")
    assert len(etas) == 1
    assert etas[0].company == "CTB"
    assert etas[0].route_id == "1"
    assert etas[0].stop_id == "C001"
    assert etas[0].estimated_time.isoformat().startswith("2026-11-28T17:10:00")


# ---------------------------------------------------------------------------
# Traffic fixtures (loaded from files to avoid line-length lint issues)
# ---------------------------------------------------------------------------

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def test_parse_detector_info_csv():
    csv_text = _load_fixture("detectors.csv")
    info = parse_detector_info_csv(csv_text)
    assert len(info) == 2
    assert "AID01101" in info
    assert info["AID01101"]["road_name"].startswith("Aberdeen Praya Road")
    assert info["AID01101"]["lat"] == 22.248091
    assert info["AID01101"]["lon"] == 114.152525


def test_parse_traffic_speed_xml():
    csv_text = _load_fixture("detectors.csv")
    root = ET.fromstring(_load_fixture("speeds.xml"))
    info = parse_detector_info_csv(csv_text)
    jams = parse_traffic_speed_xml(root, info)
    # AID99999 has no valid lanes → skipped; 2 detectors remain
    assert len(jams) == 2
    # AID01101: avg of 86 and 8 = 47 → severity 2
    j1 = next(j for j in jams if j.detector_id == "AID01101")
    assert j1.avg_speed_kmh == 47.0
    assert j1.severity == 2
    assert j1.road_name.startswith("Aberdeen Praya Road")
    assert j1.location.lat == 22.248091
    # AID01102: speed 65 → severity 1
    j2 = next(j for j in jams if j.detector_id == "AID01102")
    assert j2.avg_speed_kmh == 65.0
    assert j2.severity == 1


def test_parse_traffic_speed_xml_empty():
    root = ET.fromstring("<root><date>2026-11-28</date></root>")
    jams = parse_traffic_speed_xml(root, {})
    assert jams == []


def test_parse_traffic_news_xml():
    root = ET.fromstring(_load_fixture("traffic_news.xml"))
    incidents = parse_traffic_news_xml(root)
    assert len(incidents) == 2
    inc1 = incidents[0]
    assert inc1.incident_number == "IN-26-08706"
    assert inc1.heading_en == "Road Incident"
    assert "Heavy Traffic" in inc1.detail_en
    assert inc1.location_en == "Mong Kok Road"
    assert inc1.reported_at is not None
    assert inc1.reported_at.isoformat().startswith("2026-11-28T16:30:00")
    # second message has no AnnouncementTime → reported_at None
    assert incidents[1].reported_at is None
    assert incidents[1].incident_number == "IN-26-08707"


# ---------------------------------------------------------------------------
# Passenger volume fixtures
# ---------------------------------------------------------------------------


def test_parse_passenger_volume_csv():
    csv_text = _load_fixture("passenger_volume.csv")
    volumes = parse_passenger_volume_csv(csv_text)
    assert len(volumes) == 8
    v0 = volumes[0]
    assert v0.year_month == "201301"
    assert v0.mode == "Fran_Bus"
    assert v0.operator == "KMB"
    assert v0.avg_daily_pax == 2641.37796774194
    # verify last entry
    v_last = volumes[-1]
    assert v_last.year_month == "201302"
    assert v_last.operator == "CTB"


# ---------------------------------------------------------------------------
# Segment speed fixtures (processed road network speeds)
# ---------------------------------------------------------------------------


def test_parse_segment_speed_xml():
    root = ET.fromstring(_load_fixture("segment_speeds.xml"))
    segments = parse_segment_speed_xml(root)
    assert len(segments) == 3
    s0 = segments[0]
    assert s0.segment_id == "103495"
    assert s0.speed_kmh == 73.5
    assert s0.valid is True
    assert s0.timestamp.isoformat().startswith("2026-11-28T18:25:00")
    # segment with valid=N should still be parsed
    s2 = segments[2]
    assert s2.segment_id == "105697"
    assert s2.valid is False


def test_parse_segment_speed_xml_empty():
    root = ET.fromstring("<root><date>2026-11-28</date></root>")
    segments = parse_segment_speed_xml(root)
    assert segments == []


# ---------------------------------------------------------------------------
# Road network fixtures (speed limits + bus lanes from KML)
# ---------------------------------------------------------------------------


def test_parse_speed_limit_kml():
    root = ET.fromstring(_load_fixture("speed_limit.kml"))
    segments = parse_speed_limit_kml(root)
    # 3 placemarks, but "No Data" has no integer speed → skipped
    assert len(segments) == 2
    s0 = segments[0]
    assert s0.speed_limit_kmh == 70
    assert len(s0.coordinates) == 2
    assert s0.coordinates[0].lat == 22.471884
    assert s0.coordinates[0].lon == 114.001489
    s1 = segments[1]
    assert s1.speed_limit_kmh == 50


def test_parse_bus_lane_kml():
    root = ET.fromstring(_load_fixture("bus_lane.kml"))
    segments = parse_bus_lane_kml(root)
    assert len(segments) == 2
    s0 = segments[0]
    assert s0.time_restriction == "0700-1000"
    assert len(s0.coordinates) == 2
    assert s0.coordinates[0].lon == 114.17
    s1 = segments[1]
    assert s1.time_restriction == "0730-0930"


# ---------------------------------------------------------------------------
# Route + fare fixtures (consolidated JSON from hk-bus-crawling)
# ---------------------------------------------------------------------------


def test_parse_route_fare_json():
    data = json.loads(_load_fixture("route_fare.json"))
    routes = parse_route_fare_json(data)
    # 2 KMB routes + 1 CTB route = 3 (default companies: kmb, ctb, nlb)
    assert len(routes) == 3

    # First KMB route (outbound)
    kmb_ob = [r for r in routes if r.company == "KMB" and r.direction == 1]
    assert len(kmb_ob) == 1
    r = kmb_ob[0]
    assert r.route_id == "1"
    assert r.orig_en == "CHUK YUEN ESTATE"
    assert r.dest_en == "STAR FERRY"
    assert r.fares == [6.7, 6.7, 5.8, 5.8]
    assert len(r.stops) == 4
    assert r.stops[0].stop_id == "A1"
    assert r.stops[0].sequence == 1
    assert r.stops[0].company == "KMB"
    assert r.stops[0].location.lat == 22.345

    # KMB inbound
    kmb_ib = [r for r in routes if r.company == "KMB" and r.direction == 2]
    assert len(kmb_ib) == 1
    assert kmb_ib[0].dest_en == "CHUK YUEN ESTATE"

    # CTB route
    ctb = [r for r in routes if r.company == "CTB"]
    assert len(ctb) == 1
    assert ctb[0].route_id == "1"
    assert ctb[0].fares == [4.2, 4.2]
    assert len(ctb[0].stops) == 2
    assert ctb[0].stops[0].company == "CTB"


def test_parse_route_fare_json_company_filter():
    data = json.loads(_load_fixture("route_fare.json"))
    routes = parse_route_fare_json(data, companies={"ctb"})
    assert len(routes) == 1
    assert routes[0].company == "CTB"
