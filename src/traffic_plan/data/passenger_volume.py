"""Collector for monthly passenger volume data (Table 2.1S).

Source: Transport Department Monthly Traffic and Transport Digest.
Provides average daily passenger journeys by operator (KMB, CTB, MTRC, etc.)
by month, in thousands. Updated monthly.
"""

import csv
import io
from typing import Any

from traffic_plan.config import settings
from traffic_plan.data.base import BaseCollector
from traffic_plan.data.http import get_text
from traffic_plan.models.schemas import PassengerVolume


def parse_passenger_volume_csv(csv_text: str) -> list[PassengerVolume]:
    """Parse the Table 2.1S CSV into PassengerVolume models.

    The CSV has a BOM and quoted columns: "YR_MTH","MODE", etc.
    """
    # Strip BOM so DictReader gets clean field names
    if csv_text.startswith("\ufeff"):
        csv_text = csv_text[1:]
    reader = csv.DictReader(io.StringIO(csv_text))
    volumes: list[PassengerVolume] = []
    for row in reader:
        yr_mth = (row.get("YR_MTH") or "").strip()
        if not yr_mth:
            continue
        try:
            avg_pax = float(row.get("AVG_DAILY_PAX", "0"))
        except (ValueError, TypeError):
            continue
        volumes.append(
            PassengerVolume(
                year_month=yr_mth,
                mode=(row.get("MODE") or "").strip(),
                operator=(row.get("TTD_PTO_CODE") or "").strip(),
                avg_daily_pax=avg_pax,
            )
        )
    return volumes


class PassengerVolumeCollector(BaseCollector):
    """Fetches monthly passenger volume data from the TD digest."""

    source_name = "passenger_volume"

    async def fetch(self, **kwargs: Any) -> list[PassengerVolume]:
        """Fetch passenger volumes. Optional ``operator`` kwarg filters results."""
        operator = kwargs.get("operator")
        csv_text = await get_text(settings.passenger_volume_url)
        volumes = parse_passenger_volume_csv(csv_text)
        if operator:
            volumes = [v for v in volumes if v.operator == operator]
        return volumes
