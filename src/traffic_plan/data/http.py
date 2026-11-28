"""Shared async HTTP helpers for all collectors.

Built on httpx.AsyncClient with a single timeout and user-agent
configured from settings. Collectors call get_json / get_xml so they
stay thin and testable (parse logic lives in module-level functions).
"""

import xml.etree.ElementTree as ET
from typing import Any

import httpx

from traffic_plan.config import settings


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=settings.http_timeout_sec,
        follow_redirects=True,
        headers={"User-Agent": settings.http_user_agent, "Accept": "application/json"},
    )


async def get_json(url: str, **params: Any) -> Any:
    """GET a URL and return parsed JSON. Raises httpx.HTTPStatusError on 4xx/5xx."""
    async with _client() as client:
        resp = await client.get(url, params=params or None)
        resp.raise_for_status()
        return resp.json()


async def get_text(url: str, **params: Any) -> str:
    """GET a URL and return the raw response text (for XML / CSV)."""
    async with _client() as client:
        resp = await client.get(url, params=params or None)
        resp.raise_for_status()
        return resp.text


async def get_bytes(url: str, **params: Any) -> bytes:
    """GET a URL and return the raw response bytes (for binary files like KMZ)."""
    async with _client() as client:
        resp = await client.get(url, params=params or None)
        resp.raise_for_status()
        return resp.content


async def get_xml(url: str, **params: Any) -> ET.Element:
    """GET a URL and return the parsed XML root element."""
    text = await get_text(url, **params)
    return ET.fromstring(text)
