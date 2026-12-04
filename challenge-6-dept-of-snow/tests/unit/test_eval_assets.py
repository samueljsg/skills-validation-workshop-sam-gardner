import json
import os
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = PROJECT_ROOT / "tests" / "eval"
DATASETS = {
    "main": EVAL_DIR / "datasets" / "storm-response-dataset.json",
    "holdout": EVAL_DIR / "datasets" / "storm-response-holdout.json",
}
CONFIG_PATH = EVAL_DIR / "eval_config.yaml"
SPECIALISTS = {
    "field_dispatch_agent",
    "road_status_agent",
    "public_comms_agent",
    "policy_rag_agent",
    "live_conditions_search_agent",
}


def _cases(name: str) -> list[dict]:
    return json.loads(DATASETS[name].read_text(encoding="utf-8"))["eval_cases"]


@pytest.mark.parametrize("name", list(DATASETS))
def test_dataset_cases_are_complete(name: str) -> None:
    cases = _cases(name)
    ids = [c["eval_case_id"] for c in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case["prompt"]["parts"][0]["text"].strip()
        assert case["reference"]["response"]["parts"][0]["text"].strip()
        assert set(case["expected_specialists"]) <= SPECIALISTS
        assert set(case["forbidden_specialists"]) <= SPECIALISTS
        assert not set(case["expected_specialists"]) & set(case["forbidden_specialists"])


def test_holdout_does_not_overlap_main() -> None:
    main_prompts = {c["prompt"]["parts"][0]["text"] for c in _cases("main")}
    assert not any(c["prompt"]["parts"][0]["text"] in main_prompts for c in _cases("holdout"))
    assert len(_cases("main")) >= 16


def test_eval_config_references_existing_metric_files() -> None:
    files = re.findall(r"custom_function_file:\s*(\S+)", CONFIG_PATH.read_text(encoding="utf-8"))
    assert len(files) == 4
    for f in files:
        assert (EVAL_DIR / f).exists()


def _load_metric(filename: str):
    """Load a metric the way agents-cli does: exec the file source from the project root."""
    cwd = os.getcwd()
    os.chdir(PROJECT_ROOT)
    try:
        namespace: dict = {}
        exec(compile((EVAL_DIR / filename).read_text(encoding="utf-8"), filename, "exec"), namespace)
        return namespace["evaluate"]
    finally:
        os.chdir(cwd)


def _instance(prompt: str, response: str, calls: list[str]) -> dict:
    events = []
    for i, name in enumerate(calls):
        events.append({"content": {"parts": [{"function_call": {"id": f"c{i}", "name": name, "args": {"request": "x"}}}]}})
        events.append({"content": {"parts": [{"function_response": {"id": f"c{i}", "name": name, "response": {"result": f"{name} ok"}}}]}})
    return {
        "prompt": {"role": "user", "parts": [{"text": prompt}]},
        "response": {"role": "model", "parts": [{"text": response}]},
        "agent_data": {"turns": [{"events": events}]},
    }


def test_routing_metric_scores_expected_and_forbidden_calls() -> None:
    evaluate = _load_metric("metric_routing.py")
    case = next(c for c in _cases("main") if c["eval_case_id"] == "dispatch-block-light-truck-turnagain")
    prompt = case["prompt"]["parts"][0]["text"]

    perfect = evaluate(_instance(prompt, "Blocked by ADS-SOP-103: PLOW-ANC-07 is a LIGHT-4X4.", ["field_dispatch_agent"]))
    assert perfect["score"] == 1.0

    missed = evaluate(_instance(prompt, "Done.", []))
    assert missed["score"] == pytest.approx(1 / 3, abs=1e-3)

    greeting = next(c for c in _cases("main") if c["eval_case_id"] == "greeting-capabilities")
    over_routed = evaluate(
        _instance(greeting["prompt"]["parts"][0]["text"], "I am the ADS coordinator.", ["field_dispatch_agent"])
    )
    assert over_routed["score"] == pytest.approx(2 / 3, abs=1e-3)
