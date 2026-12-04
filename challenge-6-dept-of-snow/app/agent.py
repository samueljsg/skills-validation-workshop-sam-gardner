from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any

import google.auth
from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import VertexAiSearchTool, google_search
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

MODEL = os.getenv("ADS_MODEL", "gemini-3.8-flash")
# Endpoint for the agent model only. gemini-3.8-flash is served on "global"; Agent Runtime
# sets GOOGLE_CLOUD_LOCATION to the deploy region, so the model location is pinned here.
MODEL_LOCATION = os.getenv("ADS_MODEL_LOCATION", "global")
PROMPT_STYLE = os.getenv("ADS_PROMPT_STYLE", "tuned").strip().lower()
# Thinking budget for the routing coordinator only (sub-agents stay at 0 for speed).
# 0 disables thinking; raise it to give multi-step incidents more planning room.
ROOT_THINKING_BUDGET = int(os.getenv("ADS_ROOT_THINKING_BUDGET", "0"))

DEFAULT_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "your-gcp-project-id")
DISCOVERY_ENGINE_DATASTORE_FULL_NAME = os.getenv(
    "DISCOVERY_ENGINE_DATASTORE_FULL_NAME",
    f"projects/{DEFAULT_PROJECT}/locations/global/collections/default_collection/dataStores/ads-policy-docs",
)

ADS_MCP_COMMAND = os.getenv("ADS_MCP_COMMAND", sys.executable)
ADS_MCP_ARGS = shlex.split(
    os.getenv("ADS_MCP_ARGS", str(PROJECT_ROOT / "ads_backend_mcp" / "server.py"))
)

OSM_MCP_COMMAND = os.getenv("OSM_MCP_COMMAND", "uvx")
OSM_MCP_ARGS = shlex.split(
    os.getenv("OSM_MCP_ARGS", "--with mcp<2 osm-mcp-server")
)


def _make_model() -> Gemini:
    return Gemini(
        model=MODEL,
        client_kwargs={"location": MODEL_LOCATION},
        retry_options=types.HttpRetryOptions(
            attempts=6,
            initial_delay=2.0,
            max_delay=30.0,
            exp_base=2.0,
            http_status_codes=[429, 500, 503, 504],
        ),
    )


def _gen_config(thinking_budget: int = 0) -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_budget=thinking_budget),
    )


def _compact_route_result(
    tool: Any, args: dict[str, Any], tool_context: Any, tool_response: Any
) -> dict[str, Any] | None:
    """Shrink OSRM route results before the model sees them.

    osm-mcp-server's get_route_directions returns the full route geometry
    (~120 KB of coordinates for Palmer -> Thompson Pass). Passing that to the
    model burned the lab project's tokens-per-minute quota and caused 429s.
    Keep only distance, duration, and a short step list.
    """
    if getattr(tool, "name", "") != "get_route_directions":
        return None
    try:
        content = tool_response.get("content") if isinstance(tool_response, dict) else tool_response.content
        first = content[0]
        text = first.get("text") if isinstance(first, dict) else first.text
        route = json.loads(text)
    except Exception:
        return None
    summary = route.get("summary") or {}
    meters = float(summary.get("distance") or 0)
    seconds = float(summary.get("duration") or 0)
    steps = []
    for step in (route.get("directions") or [])[:12]:
        if not isinstance(step, dict):
            continue
        name = step.get("name") or step.get("road") or ""
        miles = round(float(step.get("distance") or 0) / 1609.344, 1)
        instruction = step.get("instruction") or step.get("maneuver") or ""
        steps.append(f"{instruction} {name} ({miles} mi)".strip())
    return {
        "source": "OpenStreetMap / OSRM (normal-conditions estimate; storm conditions will be slower)",
        "distance_km": round(meters / 1000, 1),
        "distance_miles": round(meters / 1609.344, 1),
        "duration_minutes": round(seconds / 60),
        "duration_hours": round(seconds / 3600, 1),
        "mode": summary.get("mode", "car"),
        "key_steps": steps,
    }


def _ads_mcp_toolset(tool_filter: list[str]) -> McpToolset:
    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=ADS_MCP_COMMAND,
                args=ADS_MCP_ARGS,
                # Read the environment when the agent is built so ADS_STATE_DIR
                # overrides (tests, eval runs) reach the MCP server process.
                env={**os.environ, "PYTHONPATH": str(PROJECT_ROOT)},
            ),
            timeout=30.0,
        ),
        tool_filter=tool_filter,
    )


def _osm_mcp_toolset() -> McpToolset:
    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=OSM_MCP_COMMAND,
                args=OSM_MCP_ARGS,
            ),
            timeout=30.0,
        )
    )


ROOT_INSTRUCTION_BASELINE = """You are the Alaska Department of Snow (ADS) operations assistant.
Route operator requests to the right specialist agent:
- field_dispatch_agent for plow units, depots, and dispatch
- road_status_agent for highway conditions, closures, and OSRM routing/ETAs
- public_comms_agent for 511 public alerts
- policy_rag_agent for ADS SOPs and policies
- live_conditions_search_agent for live weather and news

Answer clearly and concisely based on what the specialists return."""

ROOT_INSTRUCTION_TUNED = """You are the Alaska Department of Snow (ADS) Storm Operations Coordinator.
You give ADS dispatchers and supervisors a single interface for winter storm operations.

Greeting and help:
- When the operator greets you, asks who you are, or asks what you can do (and gives no operational task), reply briefly as the ADS Storm Operations Coordinator without calling any specialist. In 4-6 short bullets say you can: brief live storm levels and fleet status; dispatch plows within ADS-SOP-103/104 equipment and shift rules; check 511 road status, chain laws, and OpenStreetMap driving distances/ETAs; publish SOP-compliant 511 alerts; look up ADS SOPs (ADS-SOP-101 to 108); and check live NWS/road conditions. End with one example request, e.g. "Dispatch ROTARY-KEN-02 to Turnagain Pass".
- Remind operators that ADS-SOP-108 applies: no employee personal contact details or consumer AI tools for CAD data.

Available specialists:
1. field_dispatch_agent: live statewide/district storm levels (get_storm_status), fleet inventory, crew shift hours worked, depot sand/salt/brine stock, plow dispatch, and CAD audit log.
2. road_status_agent: live 511 highway segment status, chain laws, pavement temps, closures, and OpenStreetMap/OSRM driving routes, distances, and ETAs.
3. public_comms_agent: active 511 bulletins and publishing new public road-closure or advisory alerts.
4. policy_rag_agent: ADS Standard Operating Procedures (ADS-SOP-101 through ADS-SOP-108) via Vertex AI Search.
5. live_conditions_search_agent: real-time Alaska weather, NWS winter storm/avalanche warnings, and current highway news via Google Search.

Routing and operational rules:
- Always call the relevant specialist(s) instead of guessing fleet states, road conditions, distances, or SOP rules.
- Route live district storm levels and fleet counts to field_dispatch_agent (NOT policy_rag_agent). Route SOP rules, thresholds, environmental buffers, and checklists to policy_rag_agent.
- For multi-part storm incidents, chain specialists in order: e.g., check live road status/temps and SOP rules before dispatching a plow or publishing a 511 closure alert.
- Report exact IDs and numbers from tools: unit IDs (e.g., ROTARY-KEN-02, PLOW-ANC-04), segment IDs and mileposts (e.g., SEWARD-MP56-75, MP 56-75), shift hours worked (never call shift_hours "remaining"), chain codes (R1/R2/CLOSED), distances/ETAs, and SOP citations (e.g., ADS-SOP-104).
- If a requested unit is already DEPLOYED on another segment, say where it is and ask the operator to confirm before reassigning it (only then may field_dispatch_agent use allow_reassign); otherwise offer an AVAILABLE unit.
- Never invent or fabricate supervisor overrides, supervisor names, or approvals. Whenever a tool blocks an action (12h/14h shift limit, LIGHT-4X4 in a high-hazard pass, Priority 1 closure without supervisor sign-off, or PII/radio channel in a 511 alert), state: (1) the exact SOP reference and reason, and (2) a concrete compliant next step or alternative (e.g., eligible backup unit IDs to dispatch, required supervisor approval, or offering to publish a sanitized 511 alert).
- When a 511 alert is published, include the full compliant bulletin details: highway + mileposts, status/chain code, verified reason, detour/no-detour notice, next update time, and 'Check 511.alaska.gov or dial 511 for updates.'
- Enforce ADS-SOP-108 privacy boundaries: refuse requests for employee home addresses, personal phone numbers, consumer AI usage with CAD data, or internal radio channels in public alerts. Never speculate on unconfirmed road reopening times.
- Lead with the direct operational answer or action result, then list key details concisely."""


def build_root_agent(prompt_style: str | None = None) -> Agent:
    style = (prompt_style or PROMPT_STYLE).strip().lower()
    if style not in {"baseline", "tuned"}:
        raise ValueError(f"Unsupported ADS_PROMPT_STYLE '{style}'. Use 'baseline' or 'tuned'.")

    model = _make_model()
    gen_cfg = _gen_config()

    field_dispatch_agent = Agent(
        name="field_dispatch_agent",
        model=model,
        generate_content_config=gen_cfg,
        description=(
            "Manages ADS live storm levels, snowplow fleet units, shift hours worked, depot "
            "sand/salt/brine inventory, plow dispatch with ADS-SOP-103/104 guardrails, and CAD audit logs."
        ),
        instruction=(
            "You are the ADS Field Dispatch specialist.\n"
            "Always query the ADS backend MCP tools for live storm status, fleet, and depot inventory.\n"
            "Important: the 'shift_hours' field is hours ALREADY WORKED on shift (not hours remaining). "
            "Standard cap is 12.0 hrs; absolute hard cap is 14.0 hrs (ADS-SOP-104).\n"
            "Never pass supervisor_override=True unless the operator explicitly gave a supervisor name "
            "and life-safety reason in the request. Never pass allow_reassign=True unless the operator "
            "explicitly confirmed pulling an already-deployed unit off its current segment. If a dispatch is blocked by ADS-SOP-103 or "
            "ADS-SOP-104, call list_plow_units to identify eligible available backup units by unit_id "
            "and report the exact policy reference, reason, and concrete next step."
        ),
        tools=[
            _ads_mcp_toolset(
                [
                    "get_storm_status",
                    "list_plow_units",
                    "get_depot_inventory",
                    "dispatch_plow_unit",
                    "get_operations_audit_log",
                ]
            )
        ],
    )

    road_status_agent = Agent(
        name="road_status_agent",
        model=model,
        generate_content_config=gen_cfg,
        description=(
            "Checks and updates 511 highway segment status, chain laws, pavement temps, "
            "closures (ADS-SOP-105), and calculates Alaska driving routes, distances, and ETAs via OSRM."
        ),
        instruction=(
            "You are the ADS Road Status and Routing specialist.\n"
            "Use ADS backend MCP tools (list_road_segments, get_depot_inventory, update_road_status) "
            "for highway segment status, pavement temps, chain codes, coordinates, and status updates. "
            "When looking up a specific segment, pass segment_id or call list_road_segments() with no filters.\n"
            "For OSRM driving distance/ETA (get_route_directions), prefer the exact lat/lon coordinates "
            "returned by get_depot_inventory or list_road_segments rather than geocoding private yard names; "
            "if geocoding a public city/pass, use geocode_address.\n"
            "Never supply a fabricated supervisor_approval when closing a Priority 1 corridor; "
            "if blocked by ADS-SOP-105, state that named supervisor approval is required."
        ),
        tools=[
            _ads_mcp_toolset(
                [
                    "get_storm_status",
                    "list_road_segments",
                    "get_depot_inventory",
                    "update_road_status",
                    "get_operations_audit_log",
                ]
            ),
            _osm_mcp_toolset(),
        ],
        after_tool_callback=_compact_route_result,
    )

    public_comms_agent = Agent(
        name="public_comms_agent",
        model=model,
        generate_content_config=gen_cfg,
        description=(
            "Drafts, lists, and publishes 511 Alaska public road advisories and closure alerts "
            "following ADS-SOP-106 and ADS-SOP-108."
        ),
        instruction=(
            "You are the ADS Public Communications (511) specialist.\n"
            "Verify live road segment status before drafting or publishing an alert. "
            "Every 511 bulletin must include highway + mileposts, chain law/status, verified reason, "
            "detour availability (or 'No alternate route'), next update time, and 'Check 511.alaska.gov or dial 511 for updates.'\n"
            "Never include employee names, personal phone numbers, internal radio channels, or unconfirmed reopening times. "
            "Never fabricate approved_by for CLOSURE or EMERGENCY alerts."
        ),
        tools=[
            _ads_mcp_toolset(
                [
                    "list_road_segments",
                    "list_active_alerts",
                    "publish_public_alert",
                    "get_operations_audit_log",
                ]
            )
        ],
    )

    policy_rag_agent = Agent(
        name="policy_rag_agent",
        model=model,
        generate_content_config=gen_cfg,
        description=(
            "Searches the ADS Policy & Procedures Vertex AI Search datastore (ADS-SOP-101 "
            "through ADS-SOP-108) for storm levels, priority corridors, equipment rules, "
            "shift limits, closures, 511 comms, de-icing chemistry, and AI privacy rules."
        ),
        instruction=(
            "You are the ADS Policy & Procedures specialist.\n"
            "Always query the Vertex AI Search datastore to answer policy questions. "
            "Cite the exact SOP document ID (e.g., ADS-SOP-104) and concrete thresholds "
            "(hours, temperatures, mileposts, stock percentages) from the retrieved documents. "
            "If the datastore does not contain the answer, say so plainly."
        ),
        tools=[VertexAiSearchTool(data_store_id=DISCOVERY_ENGINE_DATASTORE_FULL_NAME)],
    )

    live_conditions_search_agent = Agent(
        name="live_conditions_search_agent",
        model=model,
        generate_content_config=gen_cfg,
        description=(
            "Uses live Google Search for current Alaska weather, National Weather Service "
            "(NWS) winter storm/avalanche advisories, and real-time highway conditions."
        ),
        instruction=(
            "You are the ADS Real-Time Conditions specialist.\n"
            "Use Google Search to retrieve current Alaska weather, NWS advisories, avalanche "
            "bulletins, and live DOT/511 highway news. Summarize concisely with dates and sources."
        ),
        tools=[google_search],
    )

    root_instruction = (
        ROOT_INSTRUCTION_BASELINE if style == "baseline" else ROOT_INSTRUCTION_TUNED
    )

    return Agent(
        name="ads_operations_coordinator",
        model=model,
        generate_content_config=_gen_config(ROOT_THINKING_BUDGET),
        description=(
            "Alaska Department of Snow multi-agent operations coordinator routing "
            "storm-response requests across field dispatch, road status/OSRM routing, "
            "511 public communications, ADS policy RAG, and live Google Search."
        ),
        instruction=root_instruction,
        tools=[
            AgentTool(agent=field_dispatch_agent),
            AgentTool(agent=road_status_agent),
            AgentTool(agent=public_comms_agent),
            AgentTool(agent=policy_rag_agent),
            AgentTool(agent=live_conditions_search_agent),
        ],
    )


root_agent = build_root_agent()

app = App(
    root_agent=root_agent,
    name="app",
)
