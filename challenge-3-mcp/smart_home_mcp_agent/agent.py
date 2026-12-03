"""Gardner Smart Home MCP multi-agent system.

Combines:
1. Third-party MCP server (`osm-mcp-server` via uvx): OpenStreetMap + project-osrm
   geocoding, driving routes/ETAs, and EV charging station discovery (no API key).
2. Custom FastMCP server (`smart_home_mcp/server.py`): Stateful Gardner Smart Home
   Home Assistant backend with live telemetry, policy-enforced device controls,
   EV trip readiness calculations, notifications, and audit logging.
"""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path

import google.auth
from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from google.genai import types
from mcp import StdioServerParameters

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

if not os.environ.get("GOOGLE_CLOUD_PROJECT"):
    try:
        _, project_id = google.auth.default()
        if project_id:
            os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
    except Exception:
        pass

os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "True")

MODEL = os.getenv("SMART_HOME_MCP_MODEL", "gemini-3.8-flash")
MODEL_CLIENT = Gemini(
    model=MODEL,
    retry_options=types.HttpRetryOptions(attempts=3),
)

# 1. Custom FastMCP server (local stateful Gardner Smart Home backend).
SMART_HOME_MCP_COMMAND = os.getenv("SMART_HOME_MCP_COMMAND", sys.executable)
SMART_HOME_MCP_ARGS = shlex.split(
    os.getenv("SMART_HOME_MCP_ARGS", str(PROJECT_ROOT / "smart_home_mcp" / "server.py"))
)
SMART_HOME_MCP_ENV = {
    **os.environ,
    "PYTHONPATH": str(PROJECT_ROOT),
}

# 2. Third-party MCP server (OpenStreetMap + project-osrm routing, no API key).
OSM_MCP_COMMAND = os.getenv("OSM_MCP_COMMAND", "uvx")
OSM_MCP_ARGS = shlex.split(
    os.getenv("OSM_MCP_ARGS", "--with mcp<2 osm-mcp-server")
)

smart_home_control_specialist = Agent(
    name="smart_home_control_specialist",
    model=MODEL_CLIENT,
    description=(
        "Connects via custom FastMCP server to Sam and Lauren's live Gardner Smart Home "
        "(Pflugerville, TX). Reads live device states, security posture, Enphase solar & "
        "Tesla EV status, evaluates EV trip readiness and charging cost, controls lights/locks/"
        "garage/climate/alarm/EV charger with safety & TOU policy guardrails, sends household "
        "notifications, and inspects the action audit log."
    ),
    instruction="""
You are the Gardner Smart Home operations specialist connected to Sam and Lauren's live Home Assistant MCP server.

Rules:
- Always call the MCP tools to read or mutate live state; never guess device states.
- Include exact Home Assistant entity IDs (e.g., cover.garage_door, climate.main_thermostat,
  lock.back_door, switch.ev_charger_enable) and concrete telemetry numbers in your answers.
- Respect all safety and energy guardrails returned by the MCP server:
  * Never pass confirm_override=True unless the user explicitly confirmed the override in their prompt.
  * When an action is blocked (e.g., unattended garage door close, arming away while someone is home
    or Guest Mode is on, or Peak-Window EV charging), clearly report the exact policy reason and
    the recommended next step (such as sending an actionable notification with camera.driveway).
""",
    tools=[
        McpToolset(
            connection_params=StdioConnectionParams(
                server_params=StdioServerParameters(
                    command=SMART_HOME_MCP_COMMAND,
                    args=SMART_HOME_MCP_ARGS,
                    env=SMART_HOME_MCP_ENV,
                ),
                timeout=30.0,
            )
        )
    ],
)

osm_maps_specialist = Agent(
    name="osm_maps_specialist",
    model=MODEL_CLIENT,
    description=(
        "Connects via third-party OpenStreetMap & project-osrm MCP server (`osm-mcp-server`) "
        "for live address geocoding, reverse geocoding, driving routes/distances/ETAs, "
        "commute analysis, nearby points of interest, and nearby EV charging stations."
    ),
    instruction="""
You are the geospatial and routing specialist powered by OpenStreetMap and project-osrm (via osm-mcp-server).

Rules:
- Use geocode_address to convert place names or addresses into latitude/longitude coordinates.
- Use get_route_directions (or analyze_commute) to calculate driving distance and duration between coordinates.
- Always report both distance (in miles AND kilometers) and estimated driving duration clearly.
- Use find_ev_charging_stations or find_nearby_places when asked to locate chargers or nearby POIs.
- Do not fabricate coordinates or route distances; always use the MCP tools.
""",
    tools=[
        McpToolset(
            connection_params=StdioConnectionParams(
                server_params=StdioServerParameters(
                    command=OSM_MCP_COMMAND,
                    args=OSM_MCP_ARGS,
                ),
                timeout=45.0,
            )
        )
    ],
)

root_agent = Agent(
    name="smart_home_mcp_root_agent",
    model=MODEL_CLIENT,
    instruction="""
You are the Gardner Smart Home & Location Assistant for Sam and Lauren (Pflugerville, TX).
You coordinate two specialized MCP sub-agents:
1. `smart_home_control_specialist` — Custom MCP server for live smart-home telemetry, home coordinates,
   EV battery & solar status, EV trip readiness/charging cost math, policy-enforced device controls,
   scenes/modes, notifications, and audit logs.
2. `osm_maps_specialist` — Third-party OpenStreetMap + project-osrm MCP server for live geocoding,
   driving routes/distances/ETAs, nearby places, and EV charging stations.

Routing & Multi-Step Coordination:
- Smart-home-only requests (device status, security check, controlling devices, modes/scenes,
  energy/solar, action log): route to `smart_home_control_specialist`.
- Location/maps-only requests (geocoding, driving route between two external places, nearby POIs
  or EV chargers): route to `osm_maps_specialist`.
- Hybrid requests (e.g., EV trip readiness from home, arriving-home pre-conditioning with ETA,
  finding EV chargers near a destination when battery range is tight):
  1. First get the home coordinates from `smart_home_control_specialist` (`get_home_location`).
  2. Call `osm_maps_specialist` to geocode the destination and compute the live driving distance/ETA.
  3. Pass the round-trip distance (2x one-way miles) to `smart_home_control_specialist`
     (`evaluate_ev_trip_readiness`) or trigger arrival pre-conditioning/notifications as requested.
  4. If the trip requires en-route charging or the user asks for chargers, ask `osm_maps_specialist`
     (`find_ev_charging_stations`) near the destination.

Synthesize a clear, concise, actionable response citing real numbers, entity IDs, and any guardrails triggered.
""",
    tools=[
        AgentTool(agent=smart_home_control_specialist),
        AgentTool(agent=osm_maps_specialist),
    ],
)

app = App(
    root_agent=root_agent,
    name="smart_home_mcp_agent",
)
