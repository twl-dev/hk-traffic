"""Base collector interface — all data sources implement this."""

from abc import ABC, abstractmethod
from typing import Any


class BaseCollector(ABC):
    """Extend this to add a new data source.

    Each collector is responsible for fetching, parsing, and returning
    typed records from one source. Register new collectors in the
    pipeline orchestration (see traffic_plan.api.main).
    """

    source_name: str = "base"

    @abstractmethod
    async def fetch(self, **kwargs: Any) -> list[Any]:
        """Fetch raw records from the source. Implementations should
        return a list of typed model instances from traffic_plan.models.
        """
        ...
