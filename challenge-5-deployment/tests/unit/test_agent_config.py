"""Unit tests for Challenge 5 agent configuration and structure."""

from pathlib import Path

import yaml
from google.adk.tools import google_search

from app.agent import app, root_agent

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_root_agent_name_matches_manifest() -> None:
    """Ensure root_agent.name stays in sync with agents-cli-manifest.yaml."""
    manifest_path = PROJECT_ROOT / "agents-cli-manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    expected_name = manifest["create_params"]["root_agent_name"]
    assert root_agent.name == expected_name


def test_app_wraps_root_agent() -> None:
    """Verify ADK App exposes root_agent with expected app name."""
    assert app.name == "app"
    assert app.root_agent is root_agent


def test_google_search_tool_configured() -> None:
    """Verify built-in google_search grounding tool is attached."""
    assert google_search in root_agent.tools


def test_no_hardcoded_project_id_in_agent_source() -> None:
    """Ensure GCP project ID is not hardcoded in app/agent.py."""
    agent_source = (PROJECT_ROOT / "app" / "agent.py").read_text(encoding="utf-8")
    assert "qwiklabs-gcp-" not in agent_source
