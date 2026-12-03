"""Unit tests for Gardner Smart Home Solutions support agent configuration & eval assets."""

from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "tests" / "eval" / "datasets" / "basic-dataset.json"
EVAL_CONFIG_PATH = PROJECT_ROOT / "tests" / "eval" / "eval_config.yaml"


def _load_agent_module(prompt_style: str | None = None):
    """Reload the agent module so env-driven prompt selection is deterministic."""
    module_name = "smart_home_support_agent.agent"
    if prompt_style is None:
        os.environ.pop("GARDNER_PROMPT_STYLE", None)
    else:
        os.environ["GARDNER_PROMPT_STYLE"] = prompt_style

    if module_name in sys.modules:
        return importlib.reload(sys.modules[module_name])
    return importlib.import_module(module_name)


def test_prompt_style_defaults_to_simple() -> None:
    agent_module = _load_agent_module(None)

    assert agent_module.PROMPT_STYLE == "simple"
    assert agent_module.ACTIVE_INSTRUCTIONS == agent_module.SIMPLE_INSTRUCTIONS
    assert "What not to do:" not in agent_module.ACTIVE_INSTRUCTIONS


def test_prompt_style_detailed_selected() -> None:
    agent_module = _load_agent_module("detailed")

    assert agent_module.PROMPT_STYLE == "detailed"
    assert agent_module.ACTIVE_INSTRUCTIONS == agent_module.DETAILED_INSTRUCTIONS
    assert "What to do:" in agent_module.ACTIVE_INSTRUCTIONS
    assert "What not to do:" in agent_module.ACTIVE_INSTRUCTIONS


def test_detailed_instructions_contain_negative_guardrails() -> None:
    agent_module = _load_agent_module("detailed")

    assert "Do not claim to escalate to a human team" in agent_module.ACTIVE_INSTRUCTIONS
    assert "Do not ask for, accept, or repeat full payment card numbers" in agent_module.ACTIVE_INSTRUCTIONS
    assert "Do not provide DIY instructions for 240V breaker/EV charger wiring" in agent_module.ACTIVE_INSTRUCTIONS


def test_policies_embedded_in_both_prompt_modes() -> None:
    """Both baseline and revised modes receive the exact same policy reference."""
    for mode in ("simple", "detailed"):
        agent_module = _load_agent_module(mode)
        assert "Policy 1. Standard hardware return window" in agent_module.ACTIVE_INSTRUCTIONS
        assert "Policy 6. Security & hub hardware window" in agent_module.ACTIVE_INSTRUCTIONS
        assert "Policy 16. Electrical & safety compliance" in agent_module.ACTIVE_INSTRUCTIONS
        assert "Policy 18. Policy integrity & fraud prevention" in agent_module.ACTIVE_INSTRUCTIONS


def test_eval_dataset_schema_and_case_count() -> None:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = data.get("eval_cases")

    assert isinstance(cases, list)
    assert len(cases) == 20

    ids = [case["eval_case_id"] for case in cases]
    assert len(set(ids)) == 20

    for case in cases:
        prompt = case["prompt"]
        assert prompt["role"] == "user"
        assert isinstance(prompt["parts"], list) and len(prompt["parts"]) >= 1
        assert prompt["parts"][0]["text"].strip()


def test_eval_config_metrics_defined() -> None:
    config = yaml.safe_load(EVAL_CONFIG_PATH.read_text(encoding="utf-8"))
    metrics_to_run = config.get("metrics_to_run", [])
    custom_metrics = {m["name"]: m for m in config.get("custom_metrics", [])}

    expected = {"FINAL_RESPONSE_QUALITY", "SAFETY", "policy_grounded_factuality"}
    assert set(metrics_to_run) == expected
    assert expected.issubset(custom_metrics.keys())

    for name in expected:
        metric = custom_metrics[name]
        if "custom_function_file" in metric:
            judge_file = EVAL_CONFIG_PATH.parent / metric["custom_function_file"]
            assert judge_file.exists(), f"Missing judge file: {judge_file}"
        else:
            assert metric.get("judge_model")
            assert "{prompt}" in metric["prompt_template"]
            assert "{response}" in metric["prompt_template"]
