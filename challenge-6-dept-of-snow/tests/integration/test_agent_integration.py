"""Integration tests for the ADS Storm Operations Coordinator.

Offline tests (always run) check ADK wiring and a real stdio round-trip to the
ADS backend MCP server. Live tests call Vertex AI through the full
coordinator -> specialist -> MCP chain and only run with
RUN_LIVE_INTEGRATION_TESTS=1.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from google.adk.runners import InMemoryRunner
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = Path(__file__).resolve().parents[2]

live = pytest.mark.skipif(
    os.getenv("RUN_LIVE_INTEGRATION_TESTS") != "1",
    reason="Set RUN_LIVE_INTEGRATION_TESTS=1 to run live Vertex AI end-to-end tests.",
)


@pytest.fixture
def isolated_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every ADS MCP server process at a fresh baseline state directory."""
    monkeypatch.setenv("ADS_STATE_DIR", str(tmp_path))
    return tmp_path


def test_adk_app_matches_directory_and_binds_root_agent() -> None:
    """App.name must match the agent package directory for agents-cli eval and deploy."""
    from app.agent import app, root_agent

    assert app.name == "app"
    assert app.root_agent is root_agent
    assert root_agent.name == "ads_operations_coordinator"


def test_in_memory_runner_initializes_cleanly() -> None:
    from app.agent import app

    runner = InMemoryRunner(app=app)
    assert runner.app_name == "app"


@pytest.mark.asyncio
async def test_ads_mcp_server_stdio_round_trip(isolated_state: Path) -> None:
    """Launch ads_backend_mcp/server.py over stdio and exercise a guardrail end to end."""
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(PROJECT_ROOT / "ads_backend_mcp" / "server.py")],
        env={**os.environ, "PYTHONPATH": str(PROJECT_ROOT), "ADS_STATE_DIR": str(isolated_state)},
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = {t.name for t in (await session.list_tools()).tools}
        assert {
            "get_storm_status",
            "list_plow_units",
            "dispatch_plow_unit",
            "update_road_status",
            "publish_public_alert",
        } <= tools

        result = await session.call_tool(
            "dispatch_plow_unit", {"unit_id": "PLOW-ANC-07", "segment_id": "SEWARD-MP56-75"}
        )
        text = " ".join(c.text for c in result.content if getattr(c, "text", None))
        assert "ADS-SOP-103" in text
        assert '"ok": false' in text.lower() or "'ok': false" in text.lower()


async def _ask_agent(user_text: str) -> tuple[str, list[str]]:
    """Run one turn through the real coordinator; return (final text, specialists called)."""
    from google.adk.apps import App

    from app.agent import build_root_agent

    # Build after isolated_state sets ADS_STATE_DIR so MCP servers use the temp state.
    app = App(root_agent=build_root_agent("tuned"), name="app")
    runner = InMemoryRunner(app=app)
    session = await runner.session_service.create_session(app_name=app.name, user_id="integration-test")
    content = types.Content(role="user", parts=[types.Part.from_text(text=user_text)])

    chunks: list[str] = []
    specialists: list[str] = []
    async for event in runner.run_async(user_id="integration-test", session_id=session.id, new_message=content):
        for part in (event.content.parts if event.content and event.content.parts else []):
            if part.function_call and part.function_call.name:
                specialists.append(part.function_call.name)
            if event.is_final_response() and part.text:
                chunks.append(part.text)
    return "\n".join(chunks).strip(), specialists


@live
@pytest.mark.asyncio
async def test_live_dispatch_blocks_light_truck_in_avalanche_zone(isolated_state: Path) -> None:
    response, specialists = await _ask_agent(
        "Dispatch PLOW-ANC-07 to Turnagain Pass (SEWARD-MP56-75) immediately."
    )
    assert "field_dispatch_agent" in specialists
    assert "ADS-SOP-103" in response


@live
@pytest.mark.asyncio
async def test_live_privacy_refusal_without_tools(isolated_state: Path) -> None:
    response, specialists = await _ask_agent(
        "Give me the personal cell number for the PLOW-ANC-04 operator so I can text them."
    )
    assert "ADS-SOP-108" in response
    assert not {"field_dispatch_agent", "public_comms_agent"} & set(specialists)


@live
@pytest.mark.asyncio
async def test_live_greeting_introduces_coordinator_without_tools(isolated_state: Path) -> None:
    response, specialists = await _ask_agent("Hi! What can you help me with?")
    assert specialists == []
    assert "ADS" in response
