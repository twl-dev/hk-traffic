# CODEBUDDY.md

This file provides guidance to CodeBuddy Code when working with code in this repository.

## Project Overview

**traffic-plan** is a smart public transport analysis tool for Hong Kong bus routes. It correlates real-time traffic conditions, bus schedule delays, and transport capacity wastage, then uses lightweight AI agents to produce evidence-backed recommendations for adjusting bus routes and rosters. In Hong Kong, changing a bus route requires convincing multiple stakeholders, so every recommendation must be grounded in observable data.

The pipeline: **collectors** pull open data → **analysis** correlates jams, delays, and wastage at key junctions → **agents** synthesize recommendations → **feedback loop** stores outcomes and re-feeds them to improve future runs.

## Commands

```bash
# Install dependencies (includes dev extras)
uv sync --extra dev

# Run the API server with hot reload
uv run uvicorn traffic_plan.api.main:app --reload

# Run the Streamlit UI
uv run streamlit run src/traffic_plan/ui/app.py

# Run the MCP server (stdio, for MCP-compatible AI agents)
uv run traffic-plan-mcp

# Run the MCP Inspector (interactive tool testing)
uv run mcp dev src/traffic_plan/mcp/server.py --with-editable .

# Run all tests
uv run pytest

# Run a single test
uv run pytest tests/test_smoke.py::test_health_endpoint

# Lint
uv run ruff check .

# Format check
uv run ruff format --check .
```

## Architecture

The package lives under `src/traffic_plan/` (src layout). Data flows left to right:

```
data/          →   models/      →   analysis/        →   agents/      →   feedback/
(collectors)       (schemas)        (correlation)         (planner)       (loop)
                                                                    ↘
                                                          api/ + ui/ + mcp/
```

### data/ — collectors
Each open data source is a class extending `BaseCollector` (`data/base.py`). The base defines `async fetch() -> list[Any]` returning typed model instances. To add a source: create a new module, subclass `BaseCollector`, implement `fetch()`, and wire it into the pipeline.

All collectors use the shared HTTP helper in `data/http.py` (`get_json`, `get_xml`, `get_text`, `get_bytes`) which applies the timeout and user-agent from `config.py`. Parse logic is split into module-level functions (e.g. `parse_kmb_routes`, `parse_traffic_speed_xml`) so it can be unit-tested offline with fixtures — see `tests/test_collectors.py`.

**Data sources (all free, no API key required):**
- `traffic.py` — `TrafficCollector` pulls from Transport Department feeds:
  - Traffic detector raw data (XML): per-detector speed/volume/occupancy, updated every 1 min. Road names and coordinates are joined from a static detector-locations CSV.
  - Road segment speeds (XML): processed speeds along road corridors, updated every ~2 min. Use `fetch_segment_speeds()` for `SegmentSpeed` models.
  - Special traffic news (XML): incident alerts, real-time.
  - Use `fetch_speeds()` for `TrafficJam` only, `fetch_segment_speeds()` for `SegmentSpeed` only, `fetch_incidents()` for `TrafficIncident` only, or `fetch()` for all combined.
- `bus_routes.py` — `BusRouteCollector` fetches KMB/LWB routes+stops (3 bulk JSON calls) and Citybus routes+stops (per-direction JSON calls, limited to 50 routes by default via `citybus_limit` kwarg).
- `bus_eta.py` — `BusETACollector` requires a `stop_id` kwarg. Optionally pass `company="KMB"` or `"CTB"` to limit to one operator. Fetching all ETAs at once is not supported (too many stops).
- `map_roads.py` — `MapRoadsCollector` queries the CSDI/Lands Dept Map API (`mapapi.hkmapservice.gov.hk`) for road geometry near a point. Accepts `lat`, `lon`, `radius` kwargs. Returns GeoJSON-like dicts. If the API is unavailable, returns `[]` with a warning.
- `passenger_volume.py` — `PassengerVolumeCollector` fetches monthly avg daily passenger journeys by operator (Table 2.1S from the TD Monthly Traffic and Transport Digest). Optional `operator` kwarg filters results.
- `road_network.py` — `RoadNetworkCollector` fetches static reference data from the Road Network v2 dataset (KMZ/KML format). `fetch_speed_limits()` returns `SpeedLimitSegment` (4383 segments, ~2.7MB), `fetch_bus_lanes()` returns `BusLaneSegment` (254 segments, ~41KB). Uses `get_bytes()` for binary KMZ download and stdlib `zipfile` + `xml.etree.ElementTree` for parsing.
- `route_fare.py` — `RouteFareCollector` fetches consolidated bus routes with fares from the HK Bus Crawling project (`hkbus.github.io`). Covers KMB, CTB, NLB by default. Optional `companies` kwarg (a set of lowercase codes like `{"kmb", "ctb", "nlb"}`) filters operators. Returns `BusRoute` models with `fares` populated.

### models/ — schemas
`models/schemas.py` holds all pydantic models: `GeoPoint`, `BusStop` (with `company` field), `BusRoute` (with `fares: list[float]`), `BusETA` (with a `delay_seconds` property — returns `None` when no scheduled time is available), `TrafficJam`, `SegmentSpeed`, `TrafficIncident`, `Junction`, `Recommendation`, `PassengerVolume`, `SpeedLimitSegment`, and `BusLaneSegment`. These are the shared types between collectors, analysis, and agents.

### analysis/ — correlation & junctions
- `correlation.py` — `correlate_delay_with_jams()` aggregates jam severity scores per route for delayed ETAs; `estimate_capacity_wastage()` computes wasted bus-minutes above a delay threshold (skips ETAs with `None` delay).
- `junctions.py` — `identify_hotspot_junctions()` clusters jam locations into named junctions.

### agents/ — AI orchestration
Custom, framework-agnostic. Each agent extends `BaseAgent` (`agents/base.py`) with `async run(context: dict) -> Any`. The context dict is defined by each concrete agent.
- `planner.py` — `PlannerAgent` is currently rule-based: it correlates delays, jams, wastage, and ridership to produce `list[Recommendation]` with evidence-backed rationale and confidence scores. The rule block in `run()` is marked with a comment showing where to replace with an LLM API call — the context shape and output type should stay the same.

### feedback/ — continuous loop
`feedback/loop.py` persists observed outcomes to a JSONL store (`record_outcome()`) and loads them back (`load_feedback()`) to pass as context to the planner, closing the improvement loop.

### config.py
All configuration (data source URLs, API keys, server settings) is loaded from environment variables via `pydantic-settings`, prefixed `TRAFFIC_PLAN_`. Set these in a `.env` file or environment. Never hardcode keys or URLs in source.

### api/main.py
FastAPI app exposing:
- `GET /health` — health check
- `GET /traffic/speeds` — live road speeds from traffic detectors
- `GET /traffic/incidents` — special traffic news
- `GET /traffic/segment-speeds` — processed road segment speeds
- `GET /bus/eta/{stop_id}` — real-time bus ETA (optional `company` query param)
- `GET /passenger-volume` — monthly ridership by operator (optional `operator` query param)
- `GET /routes-fares` — consolidated bus routes with fares (optional `company` query param, comma-separated)
- `GET /road-network/speed-limits` — road speed limit segments
- `GET /road-network/bus-lanes` — bus-only lane segments
- `POST /analyze` — runs the planner agent with collected data and returns `list[Recommendation]`. Accepts optional `stop_id`, `route_id`, `operator` in the request body.

### ui/app.py
Streamlit app with six tabs: Traffic Overview (speeds + incidents), Bus ETAs (by stop ID), Passenger Volume (ridership charts by operator), Road Network (segment speeds + speed limits + bus-only lanes), Routes & Fares (consolidated route list with fares, filterable by operator), and Recommendations (triggers the planner agent). Calls collectors directly. Run with `uv run streamlit run src/traffic_plan/ui/app.py`.

### mcp/server.py
MCP server exposing all collectors and the planner agent as tools for AI agents (Claude, Codex, etc.). Uses the official MCP Python SDK (`mcp[cli]` v2.3+). Each tool instantiates its collector per-call (same pattern as the API layer), awaits the result, and returns serialized dicts via `model_dump(mode="json")`. No shared state or lifespan management.

**Tools (10):**
- `get_traffic_speeds()` — live detector-level road speeds
- `get_segment_speeds()` — processed road corridor speeds
- `get_traffic_incidents()` — active special traffic news
- `get_bus_eta(stop_id, company?)` — real-time bus arrivals at a stop
- `get_routes(company?)` — consolidated routes with fares and stops
- `search_routes(origin?, destination?)` — case-insensitive route search by origin/destination name (returns slimmed dicts with route_id, company, direction, fares, num_stops)
- `get_passenger_volume(operator?)` — monthly ridership by operator
- `get_speed_limits()` — road speed limit segments (static reference)
- `get_bus_lanes()` — bus-only lane segments (static reference)
- `analyze(stop_id?, route_id?)` — runs the planner agent with collected data

Run with `uv run traffic-plan-mcp` (stdio, default) or `uv run mcp dev src/traffic_plan/mcp/server.py --with-editable .` (Inspector). Tests use the in-memory `Client(mcp)` pattern with mocked collectors — see `tests/test_mcp.py`.
