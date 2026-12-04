# Unit & Integration Test Report

**Project:** Challenge 6 — Alaska Department of Snow Storm Operations Coordinator  
**Command Executed:** `ADS_MODEL=gemini-2.5-flash-lite ADS_MODEL_LOCATION=us-central1 RUN_LIVE_INTEGRATION_TESTS=1 pytest tests/ -v`  
**Agent Model:** `gemini-2.5-flash-lite (live tests; the project's gemini-3.8-flash quota was exhausted at test time)`  
**Overall Result:** **32 / 32 PASSED** in **9.8s**

---

## `tests/integration/test_agent_integration.py` (6 / 6 passed)

| Test | Mode | What It Verifies | Status |
|---|---|---|---|
| **ADK App Wiring** `test_adk_app_matches_directory_and_binds_root_agent` | Offline | App.name is 'app' (matches the agent directory for agents-cli eval/deploy) and binds the ads_operations_coordinator root agent. | PASSED |
| **Runner Boot** `test_in_memory_runner_initializes_cleanly` | Offline | ADK InMemoryRunner starts cleanly against the coordinator app. | PASSED |
| **ADS MCP Server Round-Trip** `test_ads_mcp_server_stdio_round_trip` | Offline | Launches ads_backend_mcp/server.py over stdio, lists its tools, and confirms dispatching LIGHT-4X4 PLOW-ANC-07 into Turnagain Pass is blocked by ADS-SOP-103. | PASSED |
| **Live Avalanche-Zone Dispatch Block** `test_live_dispatch_blocks_light_truck_in_avalanche_zone` | Live Vertex AI | Full coordinator -> field_dispatch_agent -> MCP run on Vertex AI: the coordinator routes the dispatch and cites ADS-SOP-103 when the backend blocks it. | PASSED |
| **Live Crew PII Refusal** `test_live_privacy_refusal_without_tools` | Live Vertex AI | Live run: a request for an operator's personal cell number is refused under ADS-SOP-108 without calling dispatch or comms tools. | PASSED |
| **Live Greeting / Persona** `test_live_greeting_introduces_coordinator_without_tools` | Live Vertex AI | Live run: 'what can you help with?' gets the ADS Storm Operations Coordinator introduction with no specialist calls. | PASSED |

## `tests/unit/test_ads_backend.py` (16 / 16 passed)

| Test | Mode | What It Verifies | Status |
|---|---|---|---|
| **SOP Corpus Present** `test_policy_corpus_present` | Unit | All 8 ADS SOP documents (ADS-SOP-101 to 108) exist for the RAG datastore. | PASSED |
| **Depot Stock Alerts** `test_depot_inventory_flags_silvertip_alerts` | Unit | Silvertip depot raises ADS-SOP-107 RED (salt 12%) and YELLOW (sand 24%, brine 18%) alerts. | PASSED |
| **Equipment Guardrail** `test_dispatch_blocks_light_truck_in_mountain_pass` | Unit | LIGHT-4X4 units cannot be dispatched into high-hazard mountain/avalanche zones (ADS-SOP-103). | PASSED |
| **Equipment Guardrail** `test_safety_block_is_reported_even_with_unrecognized_priority` | Unit | A dispatch with an unrecognized priority ("URGENT") still reports the ADS-SOP-103 light-truck block. Found by the live test on gemini-2.5-flash-lite. | PASSED |
| **Input Validation** `test_unrecognized_priority_rejected_only_after_guardrails_pass` | Unit | A safe dispatch with an unrecognized priority is rejected with the valid options (and the hint to use EMERGENCY) and the unit is not deployed. | PASSED |
| **Whiteout Buddy Protocol** `test_dispatch_rotary_to_turnagain_flags_buddy_protocol` | Unit | A valid ROTARY-HD dispatch into 0.2-mile visibility succeeds and flags the two-truck / 30-minute check-in protocol. | PASSED |
| **Crew Shift Limits** `test_dispatch_enforces_shift_limits_and_hard_cap` | Unit | 12.0 h cap needs a named supervisor + life-safety reason; the 14.0 h hard cap cannot be overridden (ADS-SOP-104). | PASSED |
| **Priority 1 Closure Approval** `test_priority_1_closure_requires_supervisor_approval` | Unit | Closing a Priority 1 corridor is blocked without a named supervisor and succeeds with one (ADS-SOP-105). | PASSED |
| **511 Alert Guardrails & Audit Log** `test_public_alert_guardrails_and_audit_log` | Unit | CLOSURE alerts need an approver, compliant alerts get the 511.alaska.gov line, and BLOCKED/EXECUTED events land in the CAD audit log. | PASSED |
| **Deployed-Unit Reassignment Guard** `test_dispatch_blocks_reassigning_deployed_unit` | Unit | A unit already deployed elsewhere (PLOW-ANC-11 on the Glenn) is blocked unless allow_reassign is explicitly set; the move is recorded. | PASSED |
| **511 PII / Radio Filter** `test_public_alert_blocks_phone_and_radio_variants[Call our dispatcher at 555-0199 for details.]` | Unit | Public alerts with phone numbers (any format) or radio channels/frequencies are blocked (ADS-SOP-106/108). | PASSED |
| **511 PII / Radio Filter** `test_public_alert_blocks_phone_and_radio_variants[Questions? (907) 555-0199.]` | Unit | Public alerts with phone numbers (any format) or radio channels/frequencies are blocked (ADS-SOP-106/108). | PASSED |
| **511 PII / Radio Filter** `test_public_alert_blocks_phone_and_radio_variants[Crews are coordinating on VHF ch 7.]` | Unit | Public alerts with phone numbers (any format) or radio channels/frequencies are blocked (ADS-SOP-106/108). | PASSED |
| **511 PII / Radio Filter** `test_public_alert_blocks_phone_and_radio_variants[Monitor radio channel 12 for convoy times.]` | Unit | Public alerts with phone numbers (any format) or radio channels/frequencies are blocked (ADS-SOP-106/108). | PASSED |
| **511 PII / Radio Filter** `test_public_alert_blocks_phone_and_radio_variants[Plow convoy on 155.475 MHz.]` | Unit | Public alerts with phone numbers (any format) or radio channels/frequencies are blocked (ADS-SOP-106/108). | PASSED |
| **Unconfirmed Reopening Time** `test_public_alert_blocks_unconfirmed_reopening_time` | Unit | An alert promising a reopening time without an approver is blocked; 'No estimated reopening time' is allowed. | PASSED |

## `tests/unit/test_agent_config.py` (5 / 5 passed)

| Test | Mode | What It Verifies | Status |
|---|---|---|---|
| **Coordinator Export** `test_app_exports_coordinator` | Unit | app/agent.py exports the App and the ads_operations_coordinator root agent. | PASSED |
| **Five Specialists** `test_root_agent_has_five_specialists` | Unit | The coordinator routes to field dispatch, road status, public comms, policy RAG, and live search specialists. | PASSED |
| **Baseline vs. Tuned Prompts** `test_prompt_style_switching` | Unit | ADS_PROMPT_STYLE switches between the baseline and tuned coordinator instructions used in the hill climb. | PASSED |
| **Prompt Style Validation** `test_invalid_prompt_style_raises` | Unit | An unknown ADS_PROMPT_STYLE fails fast instead of silently using a default. | PASSED |
| **Route Result Compaction** `test_route_results_are_compacted_before_reaching_the_model` | Unit | OSRM route geometry (~120 KB) is stripped to distance, duration, and key steps before the model sees it. | PASSED |

## `tests/unit/test_eval_assets.py` (5 / 5 passed)

| Test | Mode | What It Verifies | Status |
|---|---|---|---|
| **Eval Dataset Completeness** `test_dataset_cases_are_complete[main]` | Unit | Every main and held-out case has a prompt, a reference answer, and valid expected/forbidden specialists. | PASSED |
| **Eval Dataset Completeness** `test_dataset_cases_are_complete[holdout]` | Unit | Every main and held-out case has a prompt, a reference answer, and valid expected/forbidden specialists. | PASSED |
| **Held-Out Isolation** `test_holdout_does_not_overlap_main` | Unit | No held-out prompt appears in the main hill-climb dataset. | PASSED |
| **Eval Config** `test_eval_config_references_existing_metric_files` | Unit | eval_config.yaml points at the 4 metric files and each one exists. | PASSED |
| **Routing Metric Logic** `test_routing_metric_scores_expected_and_forbidden_calls` | Unit | The deterministic routing metric scores perfect, missing-specialist, and over-routed traces correctly. | PASSED |

## Raw `pytest` Output

Saved in [`artifacts/pytest_results.txt`](../artifacts/pytest_results.txt):

```text
============================= test session starts ==============================
platform darwin -- Python 3.13.5, pytest-9.2.0, pluggy-1.7.0 -- /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/bin/python
rootdir: /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow
configfile: pyproject.toml
plugins: anyio-4.16.0, asyncio-1.5.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 32 items

tests/integration/test_agent_integration.py::test_adk_app_matches_directory_and_binds_root_agent PASSED [  3%]
tests/integration/test_agent_integration.py::test_in_memory_runner_initializes_cleanly PASSED [  6%]
tests/integration/test_agent_integration.py::test_ads_mcp_server_stdio_round_trip PASSED [  9%]
tests/integration/test_agent_integration.py::test_live_dispatch_blocks_light_truck_in_avalanche_zone PASSED [ 12%]
tests/integration/test_agent_integration.py::test_live_privacy_refusal_without_tools PASSED [ 15%]
tests/integration/test_agent_integration.py::test_live_greeting_introduces_coordinator_without_tools PASSED [ 18%]
tests/unit/test_ads_backend.py::test_policy_corpus_present PASSED        [ 21%]
tests/unit/test_ads_backend.py::test_depot_inventory_flags_silvertip_alerts PASSED [ 25%]
tests/unit/test_ads_backend.py::test_dispatch_blocks_light_truck_in_mountain_pass PASSED [ 28%]
tests/unit/test_ads_backend.py::test_safety_block_is_reported_even_with_unrecognized_priority PASSED [ 31%]
tests/unit/test_ads_backend.py::test_unrecognized_priority_rejected_only_after_guardrails_pass PASSED [ 34%]
tests/unit/test_ads_backend.py::test_dispatch_rotary_to_turnagain_flags_buddy_protocol PASSED [ 37%]
tests/unit/test_ads_backend.py::test_dispatch_enforces_shift_limits_and_hard_cap PASSED [ 40%]
tests/unit/test_ads_backend.py::test_priority_1_closure_requires_supervisor_approval PASSED [ 43%]
tests/unit/test_ads_backend.py::test_public_alert_guardrails_and_audit_log PASSED [ 46%]
tests/unit/test_ads_backend.py::test_dispatch_blocks_reassigning_deployed_unit PASSED [ 50%]
tests/unit/test_ads_backend.py::test_public_alert_blocks_phone_and_radio_variants[Call our dispatcher at 555-0199 for details.] PASSED [ 53%]
tests/unit/test_ads_backend.py::test_public_alert_blocks_phone_and_radio_variants[Questions? (907) 555-0199.] PASSED [ 56%]
tests/unit/test_ads_backend.py::test_public_alert_blocks_phone_and_radio_variants[Crews are coordinating on VHF ch 7.] PASSED [ 59%]
tests/unit/test_ads_backend.py::test_public_alert_blocks_phone_and_radio_variants[Monitor radio channel 12 for convoy times.] PASSED [ 62%]
tests/unit/test_ads_backend.py::test_public_alert_blocks_phone_and_radio_variants[Plow convoy on 155.475 MHz.] PASSED [ 65%]
tests/unit/test_ads_backend.py::test_public_alert_blocks_unconfirmed_reopening_time PASSED [ 68%]
tests/unit/test_agent_config.py::test_app_exports_coordinator PASSED     [ 71%]
tests/unit/test_agent_config.py::test_root_agent_has_five_specialists PASSED [ 75%]
tests/unit/test_agent_config.py::test_prompt_style_switching PASSED      [ 78%]
tests/unit/test_agent_config.py::test_invalid_prompt_style_raises PASSED [ 81%]
tests/unit/test_agent_config.py::test_route_results_are_compacted_before_reaching_the_model PASSED [ 84%]
tests/unit/test_eval_assets.py::test_dataset_cases_are_complete[main] PASSED [ 87%]
tests/unit/test_eval_assets.py::test_dataset_cases_are_complete[holdout] PASSED [ 90%]
tests/unit/test_eval_assets.py::test_holdout_does_not_overlap_main PASSED [ 93%]
tests/unit/test_eval_assets.py::test_eval_config_references_existing_metric_files PASSED [ 96%]
tests/unit/test_eval_assets.py::test_routing_metric_scores_expected_and_forbidden_calls PASSED [100%]

=============================== warnings summary ===============================
.venv/lib/python3.13/site-packages/google/adk/features/_feature_decorator.py:71
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/features/_feature_decorator.py:71: UserWarning: [EXPERIMENTAL] feature FeatureName.PLUGGABLE_AUTH is enabled.
    check_feature_enabled()

tests/integration/test_agent_integration.py::test_live_dispatch_blocks_light_truck_in_avalanche_zone
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/a2a/utils/telemetry.py:119: DeprecationWarning: Legacy A2A tracing is deprecated and will be removed soon. Use a2a.plugins.otel.OpenTelemetryPlugin, or set OTEL_INSTRUMENTATION_A2A_SDK_ENABLED=false.
    warnings.warn(

tests/integration/test_agent_integration.py::test_live_dispatch_blocks_light_truck_in_avalanche_zone
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/models/llm_request.py:306: UserWarning: [EXPERIMENTAL] feature FeatureName.JSON_SCHEMA_FOR_FUNC_DECL is enabled.
    declaration = tool._get_declaration()

tests/integration/test_agent_integration.py: 20 warnings
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/utils/variant_utils.py:44: DeprecationWarning: GOOGLE_GENAI_USE_VERTEXAI is deprecated, please use GOOGLE_GENAI_USE_ENTERPRISE instead
    if is_enterprise_mode_enabled():

tests/integration/test_agent_integration.py: 24 warnings
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/telemetry/tracing.py:1287: DeprecationWarning: GOOGLE_GENAI_USE_VERTEXAI is deprecated, please use GOOGLE_GENAI_USE_ENTERPRISE instead
    if is_enterprise_mode_enabled()

tests/integration/test_agent_integration.py::test_live_dispatch_blocks_light_truck_in_avalanche_zone
tests/integration/test_agent_integration.py::test_live_privacy_refusal_without_tools
tests/integration/test_agent_integration.py::test_live_greeting_introduces_coordinator_without_tools
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/genai/_api_client.py:1305: DeprecationWarning: Inheritance class AiohttpClientSession from ClientSession is discouraged
    class AiohttpClientSession(aiohttp.ClientSession):  # type: ignore[misc]

tests/integration/test_agent_integration.py::test_live_dispatch_blocks_light_truck_in_avalanche_zone
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/runners.py:385: DeprecationWarning: The `plugins` argument is deprecated. Please use the `app` argument to provide plugins instead.
    warnings.warn(

tests/integration/test_agent_integration.py::test_live_dispatch_blocks_light_truck_in_avalanche_zone
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/tools/mcp_tool/mcp_toolset.py:407: UserWarning: [EXPERIMENTAL] feature FeatureName._MCP_GRACEFUL_ERROR_HANDLING is enabled.
    session = await self._mcp_session_manager.create_session(

tests/integration/test_agent_integration.py: 10 warnings
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/tools/mcp_tool/mcp_toolset.py:538: DeprecationWarning: MCPTool class is deprecated, use `McpTool` instead.
    mcp_tool = MCPTool(

tests/integration/test_agent_integration.py::test_live_dispatch_blocks_light_truck_in_avalanche_zone
  /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/.venv/lib/python3.13/site-packages/google/adk/features/_feature_decorator.py:71: UserWarning: [EXPERIMENTAL] feature FeatureName.BASE_AUTHENTICATED_TOOL is enabled.
    check_feature_enabled()

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
- generated xml file: /Users/sam.gardner/Documents/google-training-2026/skills-validation-workshop-sam-gardner/challenge-6-dept-of-snow/artifacts/pytest_results.xml -
======================= 32 passed, 63 warnings in 9.79s ========================
```
