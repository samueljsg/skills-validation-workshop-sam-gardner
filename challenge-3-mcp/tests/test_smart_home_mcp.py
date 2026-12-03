"""Unit and MCP stdio protocol integration tests for Challenge 3."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from smart_home_mcp import server, state as state_mod

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point state persistence to a temporary directory for each test."""
    monkeypatch.setattr(state_mod, "STATE_DIR", tmp_path)
    monkeypatch.setattr(state_mod, "STATE_FILE", tmp_path / "home_state.json")
    monkeypatch.setattr(state_mod, "ACTION_LOG_FILE", tmp_path / "action_log.jsonl")
    return tmp_path


def test_home_location_is_pflugerville() -> None:
    loc = json.loads(server.get_home_location())
    assert loc["city"] == "Pflugerville"
    assert loc["state"] == "TX"
    assert pytest.approx(loc["latitude"], abs=0.01) == 30.44
    assert pytest.approx(loc["longitude"], abs=0.01) == -97.62


def test_garage_door_safety_guardrail_and_override() -> None:
    blocked = json.loads(server.control_entity("cover.garage_door", "close"))
    assert blocked["status"] == "blocked"
    assert blocked["policy"] == "garage_door_safety_guardrail"

    allowed = json.loads(
        server.control_entity("cover.garage_door", "close", confirm_override=True)
    )
    assert allowed["status"] == "ok"
    assert allowed["new_state"] == "closed"
    assert allowed["override_used"] is True


def test_alarm_away_blocked_when_resident_home() -> None:
    blocked = json.loads(server.control_entity("alarm_control_panel.home", "arm_away"))
    assert blocked["status"] == "blocked"
    assert blocked["policy"] == "presence_and_guest_mode_guardrail"
    assert "person.lauren" in blocked["reason"]

    # arm_home is still permitted while Lauren is home
    ok = json.loads(server.control_entity("alarm_control_panel.home", "arm_home"))
    assert ok["status"] == "ok"
    assert ok["new_state"] == "armed_home"


def test_guest_mode_protects_interior_lights() -> None:
    server.set_home_mode("guest_mode", enabled=True)
    blocked = json.loads(server.control_entity("light.living_room", "turn_off"))
    assert blocked["status"] == "blocked"
    assert blocked["policy"] == "guest_mode_lighting_guardrail"


def test_ev_peak_window_lockout_and_off_peak_allowed() -> None:
    blocked = json.loads(
        server.control_entity("switch.ev_charger_enable", "turn_on", simulated_time="17:30")
    )
    assert blocked["status"] == "blocked"
    assert blocked["policy"] == "peak_window_ev_lockout"

    allowed = json.loads(
        server.control_entity("switch.ev_charger_enable", "turn_on", simulated_time="23:30")
    )
    assert allowed["status"] == "ok"
    assert allowed["new_state"] == "on"


def test_ev_trip_readiness_tiers() -> None:
    # Short trip (30 mi round trip) fits easily within 38% SoC (~114 mi) + 15% reserve (~45 mi)
    short_trip = json.loads(server.evaluate_ev_trip_readiness(30.0))
    assert short_trip["can_complete_without_charging"] is True
    assert short_trip["requires_en_route_fast_charger"] is False

    # Medium trip (180 mi round trip) requires home top-up but fits inside 75 kWh battery
    medium_trip = json.loads(server.evaluate_ev_trip_readiness(180.0))
    assert medium_trip["can_complete_without_charging"] is False
    assert medium_trip["requires_en_route_fast_charger"] is False
    assert medium_trip["estimated_home_charge_minutes_at_11_5kw"] > 0
    assert medium_trip["off_peak_savings_usd"] > 0

    # Long trip (280 mi round trip + 15% reserve = 325 mi) exceeds full battery
    long_trip = json.loads(server.evaluate_ev_trip_readiness(280.0))
    assert long_trip["requires_en_route_fast_charger"] is True


def test_quiet_hours_notification_suppression_and_audit_log() -> None:
    server.set_home_mode("quiet_hours", enabled=True)
    suppressed = json.loads(
        server.send_household_notification("lauren", "Laundry", "Washer done", priority="normal")
    )
    assert suppressed["status"] == "suppressed_quiet_hours"

    critical = json.loads(
        server.send_household_notification(
            "both", "Garage Open", "Check camera.driveway", priority="critical", actionable=True
        )
    )
    assert critical["status"] == "delivered"

    log = json.loads(server.get_action_log(limit=5))
    assert log["count"] >= 2


@pytest.mark.asyncio
async def test_custom_mcp_server_stdio_roundtrip(tmp_path: Path) -> None:
    """Spawn smart_home_mcp/server.py over stdio and verify MCP protocol tool & resource calls."""
    env = {
        **os.environ,
        "PYTHONPATH": str(PROJECT_ROOT),
        "SMART_HOME_STATE_DIR": str(tmp_path),
    }
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(PROJECT_ROOT / "smart_home_mcp" / "server.py")],
        env=env,
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            tools_result = await session.list_tools()
            tool_names = {t.name for t in tools_result.tools}
            assert {
                "get_home_location",
                "list_entities",
                "get_security_status",
                "get_energy_and_ev_status",
                "control_entity",
                "set_home_mode",
                "evaluate_ev_trip_readiness",
                "send_household_notification",
                "get_action_log",
                "reset_demo_state",
            }.issubset(tool_names)

            resources_result = await session.list_resources()
            uris = {str(r.uri) for r in resources_result.resources}
            assert "smart-home://location" in uris
            assert "smart-home://policies" in uris

            call_result = await session.call_tool("get_home_location", {})
            payload = json.loads(call_result.content[0].text)
            assert payload["city"] == "Pflugerville"


def test_adk_agent_imports_and_wiring() -> None:
    from smart_home_mcp_agent import app, root_agent

    assert app.name == "smart_home_mcp_agent"
    assert root_agent.name == "smart_home_mcp_root_agent"
    assert len(root_agent.tools) == 2
