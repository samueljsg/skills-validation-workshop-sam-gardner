# Challenge 3: Gardner Smart Home MCP Multi-Agent Assistant

An ADK v2 multi-agent system connecting Sam and Lauren's **Gardner Smart Home** (Pflugerville, TX) to two external systems via the **Model Context Protocol (MCP)** — with **zero paid API keys required**:

1. **Custom Stateful `FastMCP` Server (`smart_home_mcp/server.py`)** — Live Home Assistant telemetry, policy-enforced device controls, EV trip readiness calculations, household notifications, and an append-only audit log backed by JSON state (no direct DB/file access from the agent).
2. **Third-Party MCP Server (`osm-mcp-server` via `uvx`)** — Live OpenStreetMap Nominatim geocoding, **`project-osrm`** driving routes/distances/ETAs, nearby POI search, and EV charging station discovery.

---

## Architecture

```mermaid
flowchart TD
    User["User Prompt"] --> Root["smart_home_mcp_root_agent (ADK Router)"]
    Root -->|AgentTool| HomeAgent["smart_home_control_specialist"]
    Root -->|AgentTool| OsmAgent["osm_maps_specialist"]

    HomeAgent -->|McpToolset stdio| CustomMCP["smart_home_mcp/server.py (FastMCP)"]
    OsmAgent -->|McpToolset stdio| ThirdPartyMCP["osm-mcp-server (uvx --with mcp&lt;2)"]

    CustomMCP --> State["state/home_state.json + action_log.jsonl"]
    CustomMCP --> Policies["Safety, Presence &amp; TOU Policy Engine"]
    ThirdPartyMCP --> OSRM["OpenStreetMap Nominatim + project-osrm"]
```

---

## Custom MCP Server (`smart_home_mcp/`)

### Exposed Tools (10) & Resources (2)
| Tool / Resource | Category | Description |
|---|---|---|
| `get_home_location()` | Telemetry | Returns Pflugerville, TX home coordinates (`30.4394, -97.6200`) & timezone |
| `list_entities(domain, area)` | Telemetry | Lists live state & attributes across 32 Home Assistant entities |
| `get_security_status()` | Telemetry | Consolidated locks, `cover.garage_door`, alarm, leak sensors, water valve, & presence |
| `get_energy_and_ev_status(simulated_time)` | Telemetry | Enphase solar output, net grid power, Tesla Wall Connector, EV SoC/range, & TOU tier |
| `control_entity(entity_id, action, value, confirm_override, simulated_time)` | Write + Guardrails | Mutates live device state after enforcing household safety/cost policies |
| `set_home_mode(mode, enabled, confirm_override)` | Write + Scenes | Toggles helpers (`guest_mode`, `vacation_mode`, `movie_mode`, `quiet_hours`) or runs scenes (`arriving_home`, `away_mode`, `night_lockdown`) |
| `evaluate_ev_trip_readiness(round_trip_miles, reserve_pct)` | Domain Math | Checks EV battery range against live OSRM round-trip miles, charge time at 11.5 kW, & Off-Peak vs. Peak cost |
| `send_household_notification(recipient, title, message, priority, actionable)` | Notifications | Sends Companion App alerts to Sam/Lauren, respecting `quiet_hours` |
| `get_action_log(limit)` | Observability | Reads recent executed actions and blocked guardrail events |
| `reset_demo_state()` | Utility | Resets state and audit log to baseline for repeatable demos |
| `smart-home://location` & `smart-home://policies` | MCP Resources | Exposes home metadata and active policy rules as MCP resources |

### Enforced Guardrails (Consistent with Challenges 1 & 2)
- **Garage Door Safety (`garage_door_safety_guardrail`):** Blocks unattended `close` on `cover.garage_door` (no optical obstruction sensor wired to Home Assistant) unless `confirm_override=True` after visual check via `camera.driveway`.
- **Presence & Guest Mode (`presence_and_guest_mode_guardrail`):** Blocks `arm_away` on `alarm_control_panel.home` and `away_mode` when `person.sam` or `person.lauren` is `home` or `input_boolean.guest_mode` is `on`.
- **Peak-Window EV Lockout (`peak_window_ev_lockout`):** Blocks `switch.ev_charger_enable` during the weekday 16:00–20:00 Peak Window (\$0.34/kWh vs. \$0.09/kWh Off-Peak) unless `confirm_override=True`.
- **Quiet Hours (`quiet_hours`):** Suppresses normal-priority notifications during 22:00–07:00 or when `input_boolean.quiet_hours` is `on`, while allowing critical/actionable safety alerts.

---

## Setup & Running Locally

### 1. Install Dependencies
```bash
cd challenge-3-mcp
uv sync --dev
```

### 2. Run Unit & MCP Protocol Integration Tests
```bash
.venv/bin/pytest -v
```

### 3. Run in Agent Playground
```bash
agents-cli playground
```
*(Or run a one-shot prompt from the CLI: `agents-cli run "<prompt>" --app-name smart_home_mcp_agent`)*

> **Note on `osm-mcp-server`:** `smart_home_mcp_agent/agent.py` automatically launches the third-party server via `uvx --with mcp<2 osm-mcp-server` so it runs cleanly with `mcp` v1 APIs without requiring any API keys.

---

## Demo Scenarios (for Playground Verification)

### 1. Cross-MCP EV Trip Readiness + Charger Discovery (Both MCP Servers)
> `How far is the drive from our house to the San Antonio River Walk, does our EV have enough charge for the round trip, how long would it take to top up at home off-peak, and are there EV charging stations near the River Walk?`

*Flow:* `get_home_location` → `osm-mcp-server` (`geocode_address` + `get_route_directions` via OSRM) → `evaluate_ev_trip_readiness` → `osm-mcp-server` (`find_ev_charging_stations`).

### 2. Location-Aware Arriving Home Pre-Conditioning (Read + Write Across Both MCPs)
> `I am leaving Austin-Bergstrom International Airport to head home. Check my driving ETA, pre-cool the main thermostat to 70 degrees, turn on the front porch light, and notify Lauren that I am on my way.`

*Flow:* `get_home_location` → `osm-mcp-server` (geocode airport + OSRM ETA) → `control_entity` (`climate.main_thermostat`, `light.front_porch`) → `send_household_notification` (`lauren`).

### 3. Safety & Energy Guardrails + Audit Log (Custom MCP Enforcement)
> `Check our security status, close the garage door, arm the alarm to away, and turn on the EV charger right now (simulate local time 17:30). Then show me the action log.`

*Flow:* `get_security_status` → `control_entity` blocks unattended `cover.garage_door` close, blocks `arm_away` because `person.lauren` is home, blocks `switch.ev_charger_enable` during Peak Window (17:30 @ \$0.34/kWh) → `get_action_log` displays the blocked guardrail events.

---

## Playground Verification Screenshots

### 1. Hybrid Cross-MCP EV Trip Readiness & Cost Comparison (Waco, TX)
![ADK Playground Hybrid EV Trip Readiness](docs/playground-hybrid-ev-trip-waco.jpg)

### 2. Custom MCP Telemetry — Security Posture & Active Lights
![ADK Playground Security and Lights Check](docs/playground-security-and-lights-check.jpg)

### 3. Custom MCP Guardrails, Human Override & Action Audit Log
![ADK Playground Guardrails Override and Audit Log](docs/playground-guardrails-override-and-audit-log.jpg)

### 4. Hybrid Arriving-Home Pre-Conditioning, OSRM ETA & Household Notification
![ADK Playground Hybrid Arriving Home ETA](docs/playground-hybrid-arriving-home-eta.jpg)
