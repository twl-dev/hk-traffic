"""Smoke tests to verify project scaffolding."""


def test_health_endpoint():
    from traffic_plan.api.main import app

    routes = [r.path for r in app.routes]
    assert "/health" in routes
    assert "/analyze" in routes
    assert "/traffic/speeds" in routes
    assert "/traffic/segment-speeds" in routes
    assert "/traffic/incidents" in routes
    assert "/bus/eta/{stop_id}" in routes
    assert "/passenger-volume" in routes
    assert "/routes-fares" in routes
    assert "/road-network/speed-limits" in routes
    assert "/road-network/bus-lanes" in routes


def test_settings_defaults():
    from traffic_plan.config import settings

    assert settings.api_port == 8000
    assert settings.kmb_api_base.startswith("https://")
    assert settings.citybus_api_base.startswith("https://")
    assert settings.traffic_news_url.endswith(".xml")


def test_models_import():
    from traffic_plan.models.schemas import (
        BusRoute,
        BusStop,
        GeoPoint,
        Recommendation,
    )

    stop = BusStop(stop_id="1", name="Test", location=GeoPoint(lat=0, lon=0), sequence=0)
    route = BusRoute(route_id="r1", company="KMB", direction=1, stops=[stop])
    assert route.stops[0].stop_id == "1"

    rec = Recommendation(
        route_id="r1",
        summary="test",
        rationale="test",
        expected_delay_reduction_sec=60,
        confidence=0.5,
    )
    assert rec.confidence == 0.5
