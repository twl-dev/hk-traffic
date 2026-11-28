"""Base agent interface — all AI agents implement this."""

from abc import ABC, abstractmethod
from typing import Any


class BaseAgent(ABC):
    """Extend this to add a new agent.

    Agents consume analysis output and produce recommendations or
    further analysis. They are deliberately framework-agnostic so
    you can plug in any LLM backend behind run().
    """

    agent_name: str = "base"

    @abstractmethod
    async def run(self, context: dict[str, Any]) -> Any:
        """Execute the agent against the provided context dict.

        The context shape is defined by each concrete agent; typically
        it includes collected data, analysis results, and prior feedback.
        """
        ...
