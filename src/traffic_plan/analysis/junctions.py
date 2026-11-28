"""Identify key junctions that are congestion hotspots."""

from traffic_plan.models.schemas import Junction, TrafficJam


def identify_hotspot_junctions(
    jams: list[TrafficJam],
    min_severity: int = 3,
) -> list[Junction]:
    """Cluster jam locations into named junctions.

    TODO: cluster using geopandas / DBSCAN on jam coordinates, then
    label each cluster with intersecting road names from map data.
    """
    return []
