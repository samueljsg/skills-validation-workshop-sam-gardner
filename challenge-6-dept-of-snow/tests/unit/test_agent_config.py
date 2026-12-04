import pytest

from app.agent import (
    ROOT_INSTRUCTION_BASELINE,
    ROOT_INSTRUCTION_TUNED,
    app,
    build_root_agent,
)


def test_app_exports_coordinator() -> None:
    assert app.name == "app"
    assert app.root_agent.name == "ads_operations_coordinator"


def test_root_agent_has_five_specialists() -> None:
    agent = build_root_agent("tuned")
    specialist_names = {tool.agent.name for tool in agent.tools}
    assert specialist_names == {
        "field_dispatch_agent",
        "road_status_agent",
        "public_comms_agent",
        "policy_rag_agent",
        "live_conditions_search_agent",
    }


def test_prompt_style_switching() -> None:
    baseline = build_root_agent("baseline")
    tuned = build_root_agent("tuned")
    assert baseline.instruction == ROOT_INSTRUCTION_BASELINE
    assert tuned.instruction == ROOT_INSTRUCTION_TUNED
    assert "ADS-SOP-104" in tuned.instruction
    assert "ADS-SOP-108" in tuned.instruction


def test_invalid_prompt_style_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported ADS_PROMPT_STYLE"):
        build_root_agent("invalid")


def test_route_results_are_compacted_before_reaching_the_model() -> None:
    import json
    from types import SimpleNamespace

    from app.agent import _compact_route_result

    raw = {
        "summary": {"distance": 366662, "duration": 16680.5, "mode": "car"},
        "directions": [{"name": "Glenn Highway", "distance": 224000}],
        "geometry": {"coordinates": [[-149.1, 61.6]] * 5000},
    }
    response = {"content": [{"type": "text", "text": json.dumps(raw)}]}

    compact = _compact_route_result(SimpleNamespace(name="get_route_directions"), {}, None, response)
    assert compact["distance_miles"] == 227.8
    assert compact["duration_hours"] == 4.6
    assert "geometry" not in compact
    assert len(json.dumps(compact)) < 600

    assert _compact_route_result(SimpleNamespace(name="list_road_segments"), {}, None, response) is None
