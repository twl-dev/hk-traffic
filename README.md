# traffic-plan

Smart public transport analysis tool for Hong Kong bus routes.

## Goal

Correlate real-time traffic conditions, bus schedule delays, and transport capacity wastage to produce reliable, evidence-backed recommendations for adjusting bus routes and rosters. In Hong Kong, changing a bus route requires convincing multiple stakeholders — this tool aims to provide the data and analysis to support those decisions.

## Data sources

All data is free and requires no API keys.

| Source | Provider | Format | Updates |
|--------|----------|--------|---------|
| Traffic detector speeds | Transport Department (DATA.GOV.HK) | XML + CSV | Every 1 min |
| Road segment speeds | Transport Department | XML | Every ~2 min |
| Special traffic news | Transport Department | XML | Real-time |
| Bus ETA (KMB/LWB) | KMB | JSON | Real-time |
| Bus ETA (Citybus) | Citybus | JSON | Real-time |
| Routes, stops & fares | HK Bus Crawling project | JSON | Daily |
| Monthly passenger volume | Transport Department | CSV | Monthly |
| Speed limits & bus lanes | Transport Department (Road Network v2) | KMZ/KML | Static |

## How it works

1. **Collectors** pull open data from multiple sources.
2. **Analysis** correlates traffic jams, bus delays, and capacity wastage at key junctions.
3. **AI agents** synthesize the analysis into route-planning recommendations.
4. **Feedback loop** stores outcomes and re-feeds them to improve future recommendations.

The pipeline flows left to right:

```
data/          →   models/      →   analysis/        →   agents/      →   feedback/
(collectors)       (schemas)        (correlation)         (planner)       (loop)
                                                                    ↘
                                                          api/ + ui/ + mcp/
```

## Setup

```bash
uv sync --extra dev
```

## Run

```bash
# API server (FastAPI)
uv run uvicorn traffic_plan.api.main:app --reload

# Streamlit UI
uv run streamlit run src/traffic_plan/ui/app.py

# MCP server (stdio — for AI agents)
uv run traffic-plan-mcp
```

## Test

```bash
uv run pytest
```

## MCP server

traffic-plan exposes all collectors and the planner agent as [MCP](https://modelcontextprotocol.io) tools, so any MCP-compatible AI agent (Claude, Codex, etc.) can query live Hong Kong bus data without the user installing an app. This is the primary interface for end users — instead of navigating a bus app with popup ads, they simply ask their AI assistant "how do I get from Sheung Shui to Kwun Tong?" and the agent calls the MCP tools to get routes, fares, live ETAs, and traffic conditions.

### Tools (10)

| Tool | Parameters | Returns |
|------|-----------|---------|
| `get_traffic_speeds` | — | Per-detector road speeds, severity, road name, GPS |
| `get_segment_speeds` | — | Processed road corridor speeds by segment ID |
| `get_traffic_incidents` | — | Active special traffic news (incidents, closures) |
| `get_bus_eta` | `stop_id` (required), `company?` | Real-time bus arrivals: route, ETA, delay, company |
| `get_routes` | `company?` (comma-separated codes) | Consolidated routes with fares and full stop lists |
| `search_routes` | `origin?`, `destination?` | Routes matching origin/destination name (case-insensitive) |
| `get_passenger_volume` | `operator?` | Monthly avg daily ridership by operator |
| `get_speed_limits` | — | Legal speed limit segments with coordinates |
| `get_bus_lanes` | — | Bus-only lane segments with time restrictions |
| `analyze` | `stop_id?`, `route_id?` | Planner agent recommendations with evidence and confidence |

`search_routes` is the key tool for point-to-point queries. It fetches all routes and filters by case-insensitive substring on origin/destination names, returning a compact result (route_id, company, direction, fares, num_stops) to keep token usage low. The agent can then call `get_bus_eta` with a specific stop_id for live arrival times.

### Usage

**Run the server (stdio, default):**

```bash
uv run traffic-plan-mcp
```

This starts the server over stdio, which is the standard transport for local MCP-compatible agents. Configure your AI agent's MCP client to launch this command.

**Interactive testing with MCP Inspector:**

```bash
uv run mcp dev src/traffic_plan/mcp/server.py --with-editable .
```

This opens a web-based inspector where you can call each tool with custom parameters and inspect the results.

**Example agent workflow:**

1. User asks: "I'm at Sheung Shui MTR, how do I get to Kwun Tong?"
2. Agent calls `search_routes(origin="sheung shui", destination="kwun tong")`
3. Agent receives route 277E (KMB, outbound, $17.6 fare, 19 stops)
4. Agent calls `get_bus_eta(stop_id="26AC17B8F05DD7F2")` for the stop nearest Sheung Shui MTR
5. Agent responds: "Take bus 277E from Sheung Shui BBI. Next bus arrives at 18:51, then every ~15 min. Full fare is $17.6."

No app installation, no ads, no language barrier — the user's existing AI assistant does all the work.
