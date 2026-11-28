"""Store outcomes and re-feed them into future planning runs."""

import json
from datetime import UTC, datetime
from pathlib import Path

from traffic_plan.config import settings


def record_outcome(recommendation_id: str, outcome: dict) -> None:
    """Append an observed outcome for a recommendation to the feedback store.

    The store is a JSONL file at settings.feedback_store_path.
    Each line: {"recommendation_id", "outcome", "recorded_at"}.
    """
    path = Path(settings.feedback_store_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "recommendation_id": recommendation_id,
        "outcome": outcome,
        "recorded_at": datetime.now(UTC).isoformat(),
    }
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def load_feedback(limit: int | None = None) -> list[dict]:
    """Load prior outcomes to pass as context to the planner agent."""
    path = Path(settings.feedback_store_path)
    if not path.exists():
        return []
    lines = path.read_text().strip().splitlines()
    entries = [json.loads(line) for line in lines if line]
    if limit:
        entries = entries[-limit:]
    return entries
