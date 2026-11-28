"""Route-planning recommendation agent.

Rule-based implementation: correlates delays, jams, wastage, and
passenger volume to produce evidence-backed recommendations.

To plug in an LLM, replace the rule block in run() with a call to your
LLM API using the same context dict. The context shape and output
type (list[Recommendation]) should stay the same.
"""

from typing import Any

from traffic_plan.agents.base import BaseAgent
from traffic_plan.analysis.correlation import (
    correlate_delay_with_jams,
    estimate_capacity_wastage,
)
from traffic_plan.models.schemas import Recommendation

# Thresholds for generating recommendations
_DELAY_THRESHOLD_SEC = 300.0  # 5 min delay triggers analysis
_JAM_SCORE_THRESHOLD = 5.0  # minimum jam correlation to flag a route
_WASTAGE_THRESHOLD_MIN = 5.0  # minimum wasted bus-minutes to flag


class PlannerAgent(BaseAgent):
    """Synthesizes analysis into evidence-backed route recommendations.

    Input context keys (expected):
        - etas: list[BusETA]
        - jams: list[TrafficJam]
        - incidents: list[TrafficIncident] (optional)
        - passenger_volumes: list[PassengerVolume] (optional)
        - feedback: list[dict] (optional, prior outcomes)

    Output: list[Recommendation]
    """

    agent_name = "planner"

    async def run(self, context: dict[str, Any]) -> list[Recommendation]:
        etas = context.get("etas", [])
        jams = context.get("jams", [])
        passenger_volumes = context.get("passenger_volumes", [])
        feedback = context.get("feedback", [])

        if not etas:
            return []

        # --- Analysis ---
        jam_scores = correlate_delay_with_jams(etas, jams)
        wastage = estimate_capacity_wastage(etas)

        # Build a ridership lookup by operator → latest avg_daily_pax
        ridership: dict[str, float] = {}
        for pv in passenger_volumes:
            existing = ridership.get(pv.operator, 0)
            if pv.avg_daily_pax > existing:
                ridership[pv.operator] = pv.avg_daily_pax

        # --- Confidence factors ---
        has_etas = bool(etas)
        has_jams = bool(jams)
        has_passengers = bool(passenger_volumes)
        base_confidence = 0.3
        if has_etas:
            base_confidence += 0.2
        if has_jams:
            base_confidence += 0.2
        if has_passengers:
            base_confidence += 0.3

        # Feedback adjustment: prior outcomes slightly raise/lower confidence
        feedback_factor = 0.0
        if feedback:
            positive = sum(1 for f in feedback if f.get("outcome", {}).get("positive"))
            feedback_factor = min(0.1, positive * 0.02) if feedback else 0.0

        # --- Generate recommendations (rule-based) ---
        # To plug in an LLM, replace this block with:
        #   return await self._llm_synthesize(context, jam_scores, wastage)
        recommendations: list[Recommendation] = []

        # Aggregate delays per route
        route_delays: dict[str, list[float]] = {}
        for eta in etas:
            if eta.delay_seconds is not None and eta.delay_seconds > 0:
                route_delays.setdefault(eta.route_id, []).append(eta.delay_seconds)

        for route_id, delays in route_delays.items():
            avg_delay = sum(delays) / len(delays)
            if avg_delay < _DELAY_THRESHOLD_SEC:
                continue

            jam_score = jam_scores.get(route_id, 0)
            wasted_min = wastage.get(route_id, 0)

            if jam_score < _JAM_SCORE_THRESHOLD and wasted_min < _WASTAGE_THRESHOLD_MIN:
                continue

            # Find the worst jam road name for this route (if any)
            worst_road = ""
            if jams:
                worst_jam = max(jams, key=lambda j: j.severity)
                worst_road = worst_jam.road_name or "unidentified road"

            # Estimate delay reduction: assume rerouting removes ~40% of
            # jam-related delay
            expected_reduction = avg_delay * 0.4 if jam_score > 0 else 0

            # Build rationale with evidence
            evidence_parts = [
                f"avg delay {avg_delay:.0f}s",
                f"jam score {jam_score:.0f}",
                f"wastage {wasted_min:.1f} bus-min",
            ]
            operator = self._guess_operator(route_id, etas)
            if operator in ridership:
                evidence_parts.append(f"ridership {ridership[operator]:.0f}k pax/day")
            if worst_road:
                evidence_parts.append(f"hotspot: {worst_road}")

            action = "reroute or add bus" if jam_score > 10 else "adjust schedule"
            recommendations.append(
                Recommendation(
                    route_id=route_id,
                    summary=f"Route {route_id}: {action} to reduce congestion"
                    + (f" near {worst_road}" if worst_road else ""),
                    rationale="; ".join(evidence_parts),
                    expected_delay_reduction_sec=expected_reduction,
                    confidence=min(1.0, base_confidence + feedback_factor),
                )
            )

        recommendations.sort(key=lambda r: r.expected_delay_reduction_sec, reverse=True)
        return recommendations

    @staticmethod
    def _guess_operator(route_id: str, etas: list) -> str:
        """Guess the operator for a route from ETA records."""
        for eta in etas:
            if eta.route_id == route_id and eta.company:
                return eta.company
        return ""
