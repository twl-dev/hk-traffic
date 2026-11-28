"""Collector for real-time bus arrival time estimates (ETA)."""

from datetime import datetime
from typing import Any

from traffic_plan.config import settings
from traffic_plan.data.base import BaseCollector
from traffic_plan.data.http import get_json
from traffic_plan.models.schemas import BusETA

_BOUND_MAP = {"O": 1, "I": 2}


def _parse_iso(dt_str: str) -> datetime | None:
    """Parse an ISO-8601 timestamp from the KMB/Citybus API (e.g. 2026-11-28T17:06:00+08:00)."""
    if not dt_str or not dt_str.strip():
        return None
    try:
        return datetime.fromisoformat(dt_str)
    except ValueError:
        return None


def parse_kmb_stop_eta(data: dict, stop_id: str) -> list[BusETA]:
    """Parse KMB stop-eta JSON into BusETA models.

    KMB returns a list of ETA entries for all routes serving a stop.
    When ``rmk_en`` is 'Scheduled Bus', the eta is a timetable time
    (treated as scheduled_time). Otherwise it's a GPS-based estimate.
    """
    etas: list[BusETA] = []
    for entry in data.get("data", []):
        eta_dt = _parse_iso(entry.get("eta", ""))
        if eta_dt is None:
            continue
        remark = entry.get("rmk_en", "")
        scheduled = eta_dt if remark == "Scheduled Bus" else None
        estimated = eta_dt if remark != "Scheduled Bus" else eta_dt
        etas.append(
            BusETA(
                route_id=entry.get("route", ""),
                stop_id=stop_id,
                estimated_time=estimated,
                scheduled_time=scheduled,
                company="KMB",
                remark=remark,
            )
        )
    return etas


def parse_citybus_stop_eta(data: dict, stop_id: str) -> list[BusETA]:
    """Parse Citybus stop-eta JSON into BusETA models."""
    etas: list[BusETA] = []
    for entry in data.get("data", []):
        eta_dt = _parse_iso(entry.get("eta", ""))
        if eta_dt is None:
            continue
        etas.append(
            BusETA(
                route_id=entry.get("route", ""),
                stop_id=stop_id,
                estimated_time=eta_dt,
                company="CTB",
                remark=entry.get("rmk_en", ""),
            )
        )
    return etas


class BusETACollector(BaseCollector):
    """Fetches real-time bus ETA from KMB and/or Citybus APIs.

    Requires a ``stop_id`` kwarg. Optionally pass ``company="KMB"`` or
    ``company="CTB"`` to fetch from only one operator.
    """

    source_name = "bus_eta"

    async def fetch(self, **kwargs: Any) -> list[BusETA]:
        stop_id = kwargs.get("stop_id")
        if not stop_id:
            raise ValueError(
                "BusETACollector.fetch requires a 'stop_id' kwarg "
                "(fetching all ETAs at once is not supported)."
            )
        company = kwargs.get("company")  # None = both
        etas: list[BusETA] = []

        if company in (None, "KMB"):
            data = await get_json(f"{settings.kmb_api_base}/stop-eta/{stop_id}")
            etas.extend(parse_kmb_stop_eta(data, stop_id))

        if company in (None, "CTB"):
            data = await get_json(f"{settings.citybus_api_base}/stop/{stop_id}/ETA")
            etas.extend(parse_citybus_stop_eta(data, stop_id))

        return etas
