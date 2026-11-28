"""Streamlit app for traffic-plan — interactive HK bus route analysis.

Run with:
    uv run streamlit run src/traffic_plan/ui/app.py
"""

import asyncio

import pandas as pd
import streamlit as st

from traffic_plan.agents.planner import PlannerAgent
from traffic_plan.data.bus_eta import BusETACollector
from traffic_plan.data.passenger_volume import PassengerVolumeCollector
from traffic_plan.data.road_network import RoadNetworkCollector
from traffic_plan.data.route_fare import RouteFareCollector
from traffic_plan.data.traffic import TrafficCollector

st.set_page_config(
    page_title="traffic-plan",
    page_icon=":bus:",
    layout="wide",
)


def _run_async(coro):
    """Run an async coroutine from sync Streamlit context."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


st.title("traffic-plan")
st.caption("Smart HK bus route analysis and planning")

tab_traffic, tab_eta, tab_volume, tab_network, tab_routes, tab_recs = st.tabs(
    [
        "Traffic Overview",
        "Bus ETAs",
        "Passenger Volume",
        "Road Network",
        "Routes & Fares",
        "Recommendations",
    ]
)

# ---------------------------------------------------------------------------
# Tab 1: Traffic Overview
# ---------------------------------------------------------------------------
with tab_traffic:
    st.header("Traffic Overview")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Road Speeds")
        if st.button("Fetch live traffic speeds", key="speeds"):
            with st.spinner("Fetching traffic detector data..."):
                try:
                    jams = _run_async(TrafficCollector().fetch_speeds())
                    if jams:
                        df = pd.DataFrame([j.model_dump(mode="json") for j in jams])
                        st.dataframe(df, use_container_width=True)
                        st.caption(f"{len(jams)} detectors reporting")
                    else:
                        st.info("No speed data returned.")
                except Exception as exc:
                    st.error(f"Failed to fetch: {exc}")

    with col2:
        st.subheader("Traffic Incidents")
        if st.button("Fetch live incidents", key="incidents"):
            with st.spinner("Fetching special traffic news..."):
                try:
                    incidents = _run_async(TrafficCollector().fetch_incidents())
                    if incidents:
                        df = pd.DataFrame([i.model_dump(mode="json") for i in incidents])
                        st.dataframe(df, use_container_width=True)
                        st.caption(f"{len(incidents)} active incidents")
                    else:
                        st.info("No active incidents.")
                except Exception as exc:
                    st.error(f"Failed to fetch: {exc}")


# ---------------------------------------------------------------------------
# Tab 2: Bus ETAs
# ---------------------------------------------------------------------------
with tab_eta:
    st.header("Bus Arrival Times")

    stop_id = st.text_input(
        "Stop ID",
        value="18492910339410B1",
        help="KMB stop IDs are 16-char hex strings. Citybus uses numeric IDs like '001075'.",
    )
    company = st.selectbox("Operator", ["Both", "KMB", "CTB"])

    if st.button("Fetch ETAs", key="etas"):
        with st.spinner(f"Fetching ETAs for stop {stop_id}..."):
            try:
                kwargs = {"stop_id": stop_id}
                if company != "Both":
                    kwargs["company"] = company
                etas = _run_async(BusETACollector().fetch(**kwargs))
                if etas:
                    df = pd.DataFrame([e.model_dump(mode="json") for e in etas])
                    st.dataframe(df, use_container_width=True)
                    st.caption(f"{len(etas)} ETA records")
                else:
                    st.info("No ETAs returned for this stop.")
            except Exception as exc:
                st.error(f"Failed to fetch: {exc}")


# ---------------------------------------------------------------------------
# Tab 3: Passenger Volume
# ---------------------------------------------------------------------------
with tab_volume:
    st.header("Passenger Volume Trends")
    st.caption("Average daily passenger journeys by operator (monthly, in thousands)")

    operator_filter = st.selectbox(
        "Filter by operator",
        ["All", "KMB", "CTB", "NWFB", "LWB", "NLB", "MTRC"],
        key="pv_operator",
    )

    if st.button("Load passenger volume", key="pv"):
        with st.spinner("Fetching monthly ridership data..."):
            try:
                kwargs = {}
                if operator_filter != "All":
                    kwargs["operator"] = operator_filter
                volumes = _run_async(PassengerVolumeCollector().fetch(**kwargs))
                if volumes:
                    df = pd.DataFrame([v.model_dump() for v in volumes])
                    df["date"] = pd.to_datetime(df["year_month"], format="%Y%m")
                    df = df.sort_values("date")

                    operators = df["operator"].unique()
                    for op in operators:
                        op_df = df[df["operator"] == op]
                        st.line_chart(
                            op_df.set_index("date")["avg_daily_pax"],
                            use_container_width=True,
                            title=f"{op} — avg daily pax (thousands)",
                        )
                    st.dataframe(df, use_container_width=True)
                else:
                    st.info("No passenger volume data returned.")
            except Exception as exc:
                st.error(f"Failed to fetch: {exc}")


# ---------------------------------------------------------------------------
# Tab 4: Road Network
# ---------------------------------------------------------------------------
with tab_network:
    st.header("Road Network Reference Data")
    st.caption("Static reference data from the Transport Department Road Network v2 dataset")

    col_net1, col_net2, col_net3 = st.columns(3)

    with col_net1:
        st.subheader("Segment Speeds")
        st.caption("Processed speeds along road corridors (updated every ~2 min)")
        if st.button("Fetch segment speeds", key="seg_speeds"):
            with st.spinner("Fetching segment speed data..."):
                try:
                    segments = _run_async(TrafficCollector().fetch_segment_speeds())
                    if segments:
                        df = pd.DataFrame([s.model_dump(mode="json") for s in segments])
                        st.dataframe(df, use_container_width=True)
                        st.caption(f"{len(segments)} segments reporting")
                    else:
                        st.info("No segment speed data returned.")
                except Exception as exc:
                    st.error(f"Failed to fetch: {exc}")

    with col_net2:
        st.subheader("Speed Limits")
        st.caption("Legal speed limits for road segments (static reference)")
        if st.button("Fetch speed limits", key="speed_limits"):
            with st.spinner("Fetching speed limit data (~2.7MB KMZ)..."):
                try:
                    segments = _run_async(RoadNetworkCollector().fetch_speed_limits())
                    if segments:
                        df = pd.DataFrame(
                            [
                                {
                                    "speed_limit_kmh": s.speed_limit_kmh,
                                    "num_points": len(s.coordinates),
                                }
                                for s in segments
                            ]
                        )
                        st.dataframe(df, use_container_width=True)
                        st.caption(f"{len(segments)} speed limit segments")
                    else:
                        st.info("No speed limit data returned.")
                except Exception as exc:
                    st.error(f"Failed to fetch: {exc}")

    with col_net3:
        st.subheader("Bus-Only Lanes")
        st.caption("Dedicated bus lanes with time restrictions")
        if st.button("Fetch bus lanes", key="bus_lanes"):
            with st.spinner("Fetching bus lane data..."):
                try:
                    segments = _run_async(RoadNetworkCollector().fetch_bus_lanes())
                    if segments:
                        df = pd.DataFrame(
                            [
                                {
                                    "time_restriction": s.time_restriction,
                                    "num_points": len(s.coordinates),
                                }
                                for s in segments
                            ]
                        )
                        st.dataframe(df, use_container_width=True)
                        st.caption(f"{len(segments)} bus-only lane segments")
                    else:
                        st.info("No bus lane data returned.")
                except Exception as exc:
                    st.error(f"Failed to fetch: {exc}")


# ---------------------------------------------------------------------------
# Tab 5: Routes & Fares
# ---------------------------------------------------------------------------
with tab_routes:
    st.header("Bus Routes & Fares")
    st.caption("Consolidated routes with fares from the HK Bus Crawling project")

    company_select = st.multiselect(
        "Operators",
        ["kmb", "ctb", "nlb", "nwfb", "lwb", "gmb"],
        default=["kmb", "ctb", "nlb"],
        key="rf_companies",
    )
    route_filter = st.text_input(
        "Filter by route ID (optional)",
        value="",
        key="rf_route_filter",
    )

    if st.button("Load routes", key="routes_fares"):
        with st.spinner("Fetching route and fare data..."):
            try:
                companies = set(company_select) if company_select else None
                routes = _run_async(RouteFareCollector().fetch(companies=companies))
                if route_filter:
                    routes = [r for r in routes if r.route_id == route_filter]

                if routes:
                    df = pd.DataFrame(
                        [
                            {
                                "route_id": r.route_id,
                                "company": r.company,
                                "direction": r.direction,
                                "origin": r.orig_en,
                                "destination": r.dest_en,
                                "num_stops": len(r.stops),
                                "fares": ", ".join(f"${f:.1f}" for f in r.fares),
                            }
                            for r in routes
                        ]
                    )
                    st.dataframe(df, use_container_width=True)
                    st.caption(f"{len(routes)} routes loaded")
                else:
                    st.info("No routes found matching the criteria.")
            except Exception as exc:
                st.error(f"Failed to fetch: {exc}")


# ---------------------------------------------------------------------------
# Tab 6: Recommendations
# ---------------------------------------------------------------------------
with tab_recs:
    st.header("AI Recommendations")
    st.caption("Rule-based analysis correlating delays, jams, and ridership")

    stop_id_rec = st.text_input(
        "Stop ID for ETA analysis (optional)",
        value="18492910339410B1",
        key="rec_stop",
    )

    if st.button("Run analysis", key="analyze", type="primary"):
        with st.spinner("Collecting data and running planner agent..."):
            try:
                traffic = TrafficCollector()
                jams = _run_async(traffic.fetch_speeds())

                etas = []
                if stop_id_rec:
                    etas = _run_async(BusETACollector().fetch(stop_id=stop_id_rec))

                pv = _run_async(PassengerVolumeCollector().fetch())

                agent = PlannerAgent()
                recommendations = _run_async(
                    agent.run(
                        context={
                            "etas": etas,
                            "jams": jams,
                            "passenger_volumes": pv,
                        }
                    )
                )

                if recommendations:
                    df = pd.DataFrame([r.model_dump() for r in recommendations])
                    st.dataframe(df, use_container_width=True)
                    st.caption(f"{len(recommendations)} recommendations generated")
                else:
                    st.info(
                        "No recommendations. This may mean no significant delays "
                        "were detected, or no stop_id was provided for ETA data."
                    )
            except Exception as exc:
                st.error(f"Analysis failed: {exc}")
