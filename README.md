# traffic-plan

**Live Hong Kong bus data for AI agents, developers, and researchers.**

traffic-plan consolidates Hong Kong's fragmented public transport open data — bus routes, fares, live arrival times, traffic conditions, and road network reference data — into a single, clean API and MCP server. No API keys, no proprietary data, no app to install.

Query it through your AI assistant (Claude, Codex, etc.) via MCP, build on top of it via the FastAPI or Streamlit UI, or use the Python collectors directly for research and analysis.

---

## Who is this for?

### Expats and travellers

You just landed in Hong Kong. You don't know which bus app to install, and the ones you find are full of popup ads and Chinese-only interfaces. Instead, you open your AI assistant and ask:

> "I'm at Sheung Shui MTR. How do I get to Kwun Tong by bus?"

Your assistant queries traffic-plan's MCP tools, finds route 277E, checks the live ETA at the nearest stop, and tells you: the next bus arrives in 4 minutes, the fare is $17.6, and it runs every ~15 minutes. No app, no ads, any language.

### Developers

Build HK transit features into your own app, dashboard, or bot. The FastAPI server exposes REST endpoints for all data sources, or you can use the Python collectors directly as a library:

```python
from traffic_plan.data.bus_eta import BusETACollector

etas = await BusETACollector().fetch(stop_id="26AC17B8F05DD7F2", company="KMB")
# → [BusETA(route_id="277E", estimated_time=..., delay_seconds=...), ...]
```

Every collector returns typed Pydantic models with full validation. Parse logic is split into module-level functions so you can unit-test offline with fixtures.

### Students and researchers

Studying Hong Kong's transport system? traffic-plan gives you clean, structured access to the same data the Transport Department publishes — but already parsed, correlated, and ready to analyse:

- **Traffic flow**: per-detector speeds and road corridor segment speeds, updated every 1–2 minutes
- **Bus performance**: live ETAs with delay computation (scheduled vs actual arrival)
- **Capacity analysis**: monthly ridership by operator, delay-jam correlation, wasted bus-minutes estimation
- **Network reference**: legal speed limits (4,383 segments), bus-only lanes (254 segments) with time restrictions
- **Route coverage**: consolidated routes, stops, and fares across KMB, Citybus, and NLB

The analysis module (`analysis/correlation.py`) provides ready-made functions for correlating bus delays with traffic jam severity and estimating capacity wastage — a starting point for transport research projects.

---

## What data is included?

All data comes from free Hong Kong government open data sources and community projects. No API keys, no paid tiers, no proprietary data.

| Data | Source | Coverage | Updates |
|------|--------|----------|---------|
| **Bus routes, stops & fares** | HK Bus Crawling project | KMB, LWB, Citybus, NLB | Daily |
| **Live bus ETA** | KMB + Citybus official APIs | Per-stop arrivals | Real-time |
| **Traffic detector speeds** | Transport Department (DATA.GOV.HK) | Strategic roads, ~700+ detectors | Every 1 min |
| **Road segment speeds** | Transport Department | Processed corridor speeds | Every ~2 min |
| **Traffic incidents** | Transport Department | Special traffic news | Real-time |
| **Monthly ridership** | Transport Department (Table 2.1S) | By operator | Monthly |
| **Speed limits** | Transport Department (Road Network v2) | 4,383 road segments | Static |
| **Bus-only lanes** | Transport Department (Road Network v2) | 254 segments with time restrictions | Static |

---

## Quick start

```bash
# Clone and install
git clone git@github.com:twl-dev/hk-traffic.git
cd hk-traffic
uv sync --extra dev
```

### Use with your AI agent (MCP server)

The primary interface for end users. Start the MCP server, configure your AI agent to connect, then just ask questions in natural language.

```bash
uv run traffic-plan-mcp
```

Or test interactively with the MCP Inspector:

```bash
uv run mcp dev src/traffic_plan/mcp/server.py --with-editable .
```

**Example — "Sheung Shui to Kwun Tong":**

1. You ask your AI assistant: "I'm at Sheung Shui MTR. How do I get to Kwun Tong?"
2. The assistant calls `search_routes(origin="sheung shui", destination="kwun tong")`
3. It receives route 277E — KMB, outbound, $17.6 fare, 19 stops
4. It calls `get_bus_eta(stop_id="26AC17B8F05DD7F2")` for the stop nearest Sheung Shui MTR
5. It responds: "Take bus 277E from Sheung Shui BBI. Next bus in 4 minutes, then every ~15 min. Fare is $17.6."

No app installation. No ads. Any language. Your AI assistant does the research.

### Use as a REST API

```bash
uv run uvicorn traffic_plan.api.main:app --reload
```

Endpoints: `/traffic/speeds`, `/traffic/segment-speeds`, `/traffic/incidents`, `/bus/eta/{stop_id}`, `/routes-fares`, `/passenger-volume`, `/road-network/speed-limits`, `/road-network/bus-lanes`, `/analyze`, `/health`. See `CODEBUDDY.md` for full details.

### Use the interactive UI

```bash
uv run streamlit run src/traffic_plan/ui/app.py
```

Six tabs: Traffic Overview, Bus ETAs, Passenger Volume, Road Network, Routes & Fares, and Recommendations.

### Use as a Python library

```python
import asyncio
from traffic_plan.data.route_fare import RouteFareCollector
from traffic_plan.data.bus_eta import BusETACollector
from traffic_plan.data.traffic import TrafficCollector

async def main():
    # Search routes
    routes = await RouteFareCollector().fetch(companies={"kmb"})
    route_277e = [r for r in routes if r.route_id == "277E"]

    # Live ETAs at a stop
    etas = await BusETACollector().fetch(stop_id="26AC17B8F05DD7F2", company="KMB")

    # Current traffic conditions
    jams = await TrafficCollector().fetch_speeds()
    incidents = await TrafficCollector().fetch_incidents()

asyncio.run(main())
```

---

## MCP tools

The MCP server exposes 10 tools that any MCP-compatible AI agent can call:

| Tool | Parameters | Returns |
|------|-----------|---------|
| `search_routes` | `origin?`, `destination?` | Routes matching origin/destination name (case-insensitive). Returns route_id, company, direction, fares, num_stops. |
| `get_routes` | `company?` (comma-separated codes) | Full route data with fares and complete stop lists |
| `get_bus_eta` | `stop_id` (required), `company?` | Real-time arrivals: route, ETA, scheduled time, delay, company |
| `get_traffic_speeds` | — | Per-detector road speeds, severity (1-5), road name, GPS |
| `get_segment_speeds` | — | Processed road corridor speeds by segment ID |
| `get_traffic_incidents` | — | Active special traffic news (incidents, road closures) |
| `get_passenger_volume` | `operator?` | Monthly avg daily ridership by operator |
| `get_speed_limits` | — | Legal speed limit segments with coordinates |
| `get_bus_lanes` | — | Bus-only lane segments with time restrictions |
| `analyze` | `stop_id?`, `route_id?` | AI planner recommendations: route adjustments with evidence and confidence scores |

---

## Architecture

```
data/          →   models/      →   analysis/        →   agents/      →   feedback/
(collectors)       (schemas)        (correlation)         (planner)       (loop)
                                                                    ↘
                                                          api/ + ui/ + mcp/
```

- **data/** — Collectors pull open data from multiple HK government and community APIs. Each collector extends `BaseCollector` with an async `fetch()` method. Parse logic is split into module-level functions for offline unit testing.
- **models/** — Pydantic v2 schemas shared across all modules: `BusRoute`, `BusETA`, `TrafficJam`, `SegmentSpeed`, `Recommendation`, etc.
- **analysis/** — Correlates bus delays with traffic jam severity, estimates capacity wastage, and identifies hotspot junctions.
- **agents/** — `PlannerAgent` synthesises collected data into evidence-backed route recommendations. Currently rule-based with a clear extension point for LLM integration.
- **feedback/** — JSONL store that records observed outcomes and re-feeds them to improve future recommendations.
- **api/** — FastAPI REST endpoints for all data sources.
- **ui/** — Streamlit interactive dashboard.
- **mcp/** — MCP server exposing all collectors and the planner as tools for AI agents.

See `CODEBUDDY.md` for detailed module documentation.

---

## Testing

```bash
# All tests (47 tests: collectors, analysis, agent, MCP, smoke)
uv run pytest

# Lint
uv run ruff check .

# Format check
uv run ruff format --check .
```

Tests use offline fixtures (CSV, XML, JSON, KML) so they run without network access.

---

## Tech stack

- **Python 3.11+** with `uv` package manager
- **Pydantic v2** for schemas and settings
- **httpx** for async HTTP
- **FastAPI** for the REST API
- **Streamlit** for the UI
- **MCP Python SDK v2.3+** for the AI agent interface
- All data sources are free HK open data — no API keys required

---

## License

MIT
