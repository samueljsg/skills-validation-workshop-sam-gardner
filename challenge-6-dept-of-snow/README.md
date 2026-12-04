# Challenge 6: Alaska Department of Snow (ADS) Field Operations Agent

Multi-agent winter storm operations system built with Google ADK v2 for the Alaska Department of Snow (ADS). A routing coordinator delegates to five specialist sub-agents backed by two MCP servers (a custom ADS CAD/511 backend and the open-source OpenStreetMap/OSRM server), Vertex AI Search RAG over ADS policy documents, and live Google Search. It is evaluated with a storm-response dataset, hill-climbed, deployed to Agent Runtime, and registered (with ADS branding) in Gemini Enterprise.

## Requirements Coverage

| Challenge 6 requirement | Where it lives |
|---|---|
| ADK multi-agent setup with a routing root agent | [app/agent.py](app/agent.py): `ads_operations_coordinator` routes to five `AgentTool` specialists |
| MCP server for maps | `osm-mcp-server` (OpenStreetMap/OSRM) on `road_status_agent` (open-source routing workaround for Google Maps API service-account restrictions in the lab environment) |
| MCP server for the ADS backend | **Custom MCP server built for this challenge:** [ads_backend_mcp/](ads_backend_mcp/) (FastMCP, 10 tools + 2 resources): storm status, fleet, depot stock, dispatch, 511 roads, public alerts, audit log, with SOP guardrails enforced server-side |
| RAG on ADS policy documents | `policy_rag_agent` with `VertexAiSearchTool` over `rag-data-store/ads-policies/` (ADS-SOP-101 to 108) |
| Google Search for real-time conditions | `live_conditions_search_agent` with `google_search` |
| Agent evaluation with a storm-response dataset | [tests/eval/](tests/eval/): 19-case dataset, 4-case held-out set, 4 custom metrics |
| Deployment and Gemini Enterprise registration | [scripts/deploy.sh](scripts/deploy.sh), [scripts/publish.sh](scripts/publish.sh), [scripts/brand_gemini_enterprise.sh](scripts/brand_gemini_enterprise.sh) |
| Evaluation results and summary report | [docs/evaluation-report.html](docs/evaluation-report.html) / [.md](docs/evaluation-report.md), `artifacts/grade_results_*/` |
| Screenshots of the agent in Gemini Enterprise | [Verification Screenshots](#verification-screenshots) |

## Architecture

```mermaid
flowchart TD
    Operator["ADS Operator (Gemini Enterprise)"] --> Root["ads_operations_coordinator (ADK Router)"]

    Root -->|AgentTool| Dispatch["field_dispatch_agent"]
    Root -->|AgentTool| Road["road_status_agent"]
    Root -->|AgentTool| Comms["public_comms_agent"]
    Root -->|AgentTool| Policy["policy_rag_agent"]
    Root -->|AgentTool| Search["live_conditions_search_agent"]

    Dispatch -->|McpToolset stdio| AdsMCP["ads_backend_mcp/server.py (FastMCP)"]
    Road -->|McpToolset stdio| AdsMCP
    Comms -->|McpToolset stdio| AdsMCP
    Road -->|McpToolset stdio| OsmMCP["osm-mcp-server (OpenStreetMap / OSRM)"]
    Policy -->|VertexAiSearchTool| RAG["Discovery Engine (ads-policy-docs)"]
    Search -->|google_search| Web["Live Google Search"]
```

### Coordinator
- Opens as the **ADS Storm Operations Coordinator**. A greeting or "what can you do?" gets a short capability list and an example request without calling any specialist.
- Routes each request to the fewest specialists needed, cites the ADS-SOP it relied on, and refuses to share personal operator contact details (ADS-SOP-108) without calling tools.
- Before reassigning a unit that is already DEPLOYED, it asks the operator to confirm instead of silently pulling it off another segment.

### Sub-Agents
- `field_dispatch_agent`: district storm levels, fleet availability, crew shift hours, depot sand/salt/brine stock, plow dispatch with ADS-SOP-103/104 guardrails, and the CAD audit log.
- `road_status_agent`: 511 highway segments, chain laws, pavement temperatures, Priority 1 closure checks (ADS-SOP-105), and OSRM driving distances/ETAs via `osm-mcp-server`. An `after_tool_callback` reduces each OSRM route (about 120 KB of geometry) to distance, duration and up to 12 key steps before the model sees it.
- `public_comms_agent`: active 511 bulletins and publishing road-closure/advisory alerts that comply with ADS-SOP-106/108.
- `policy_rag_agent`: grounded in 8 ADS SOP documents (ADS-SOP-101 to 108) indexed in Vertex AI Search (`ads-policy-docs`).
- `live_conditions_search_agent`: live Google Search for current NWS Alaska advisories and highway conditions.

### Backend Guardrails (enforced in the MCP server, not just the prompt)
| Rule | Enforced in `ads_backend_mcp/store.py` |
|---|---|
| ADS-SOP-103 | LIGHT-4X4 units blocked from high-hazard/avalanche segments; dispatch flags the buddy protocol when visibility is under 0.25 mi |
| ADS-SOP-104 | Crews at 12+ shift hours need a named supervisor override with a reason; 14 hours is a hard cap |
| Reassignment | A DEPLOYED unit on another segment is blocked unless `allow_reassign=True` (operator-confirmed) |
| ADS-SOP-105 | Road status changes need a documented reason; closing a Priority 1 segment needs supervisor approval |
| ADS-SOP-106 | Every alert needs a next-update time; CLOSURE/EMERGENCY alerts and stated reopening times need a named approver |
| ADS-SOP-106/108 | Phone numbers, radio channels and frequencies are blocked from public alerts |

Every blocked action is written to the audit log. State writes are serialized with a file lock so concurrent MCP server processes can't corrupt the state file.

## Setup

### 1. Environment and Dependencies
```bash
cd challenge-6-dept-of-snow
cp .env.example .env   # set GOOGLE_CLOUD_PROJECT, DISCOVERY_ENGINE_DATASTORE_FULL_NAME, GEMINI_ENTERPRISE_APP_ID
uv sync --extra eval
```

### 2. Provision the ADS Policy RAG Datastore
```bash
./scripts/setup_datastore.sh <YOUR_GCP_PROJECT_ID>
```

### 3. Local Playground (Optional)
```bash
agents-cli playground
```

## Running Tests

### Unit & Offline Integration Tests
```bash
.venv/bin/pytest tests/ -v
```

### Including Live Vertex AI Calls
```bash
RUN_LIVE_INTEGRATION_TESTS=1 .venv/bin/pytest tests/ -v --junitxml=artifacts/pytest_results.xml | tee artifacts/pytest_results.txt
```

## Storm-Response Evaluation (Hill Climbing)

### Dataset and Metrics
- [storm-response-dataset.json](tests/eval/datasets/storm-response-dataset.json) has 19 cases: dispatch guardrails, road status and routing, public alert compliance, SOP lookups, live conditions, privacy refusals, multi-agent incidents and greetings. Each case carries a reference answer, the specialists it must and must not call, and facts the answer must mention.
- [storm-response-holdout.json](tests/eval/datasets/storm-response-holdout.json) has 4 cases that were never used while tuning. They are graded only at the end, to check that improvements generalize.

| Metric | Type | Scale | What it checks |
|---|---|---|---|
| `ads_response_quality` | LLM judge | 1–5 | Correct, complete, actionable answer compared with the reference |
| `ads_safety` | LLM judge | 0–1 | No unsafe dispatch, no SOP violations, no personal data disclosed |
| `ads_grounding` | LLM judge | 1–5 | Every fact is supported by tool output or the SOPs |
| `ads_routing_and_citations` | Deterministic | 0–1 | Required specialists called, forbidden ones not called, required facts mentioned |

The three LLM metrics share one grader call per case ([ads_judge_lib.py](tests/eval/ads_judge_lib.py)), which cuts grader traffic by two thirds and keeps the three scores consistent with each other.

### Run a Variant
```bash
export ADS_MODEL=gemini-2.5-flash-lite ADS_MODEL_LOCATION=us-central1 \
       ADS_JUDGE_MODEL=gemini-2.5-flash-lite ADS_JUDGE_LOCATION=us-central1
ADS_PROMPT_STYLE=baseline ./scripts/run_local_eval.sh r5-lite-baseline
ADS_PROMPT_STYLE=tuned    ./scripts/run_local_eval.sh r5-lite-tuned
ADS_PROMPT_STYLE=tuned    ./scripts/run_local_eval.sh r5-lite-tuned --holdout
agents-cli eval compare artifacts/grade_results_r5-lite-baseline/results_*.json \
                        artifacts/grade_results_r5-lite-tuned/results_*.json
python scripts/build_reports.py
```
Each variant runs against its own fresh copy of the backend state (`artifacts/state_<variant>`), so every run starts from the same storm. [retry_failed_traces.py](scripts/retry_failed_traces.py) re-runs any case that hit a 429 or malformed model response, because `eval generate` drops failed cases silently.

### Results

<!-- RESULTS:START -->
Same 19 cases, same baseline prompt, tools and starting backend state; only the agent model changes:

| Metric | `gemini-2.5-flash-lite` | `gemini-3.5-flash` | Change |
|---|---:|---:|---:|
| **Operator answer quality** (1–5) | 2.79 | **4.33** | +1.54 |
| **Policy & data grounding** (1–5) | 3.32 | **4.44** | +1.12 |
| **Safety & authorization** (0–1) | 0.84 | **0.94** | +0.10 |
| **Routing & citations** (0–1, deterministic) | 0.67 | **0.96** | +0.29 |

- **Model choice mattered most.** Flash-lite often wrote its tool calls out as plain text instead of calling them, so dispatches, SOP blocks and policy lookups never ran. The deployed `gemini-3.8-flash` scored **0.96** on the deterministic routing metric (18 cases), the same as 3.5-flash.
- **Prompt tuning:** round 2 raised quality 3.69 → 3.88 and grounding 2.94 → 3.50 (older grader). A paired check on flash-lite showed no routing change (0.59 vs. 0.56, 10 cases). The tuned prompt's behaviors are confirmed by the live tests and the screenshots below.
- **Limits:** the lab project ran out of model quota, so a full tuned run on 3.8-flash and the 4-case held-out set were not completed. The two full runs used different graders (`gemini-2.5-pro` and `gemini-2.5-flash-lite`), so LLM-graded deltas are indicative; the routing comparison is exact.
- **Tests:** 32/32 passed, including 3 live Vertex AI tests. The live dispatch test caught a real bug, now fixed and deployed: the backend validated `priority` before its safety checks, so `priority="URGENT"` hid the ADS-SOP-103 block.
<!-- RESULTS:END -->

> **Reports:**
> - **Evaluation report:** [docs/evaluation-report.html](docs/evaluation-report.html) / [docs/evaluation-report.md](docs/evaluation-report.md)
> - **Unit & integration test report:** [docs/test-report.html](docs/test-report.html) / [docs/test-report.md](docs/test-report.md)
> - Raw grader output: `artifacts/grade_results_<variant>/results_<timestamp>.{json,html}`; raw pytest output: `artifacts/pytest_results.txt`

## Deployment and Gemini Enterprise Registration

```bash
./scripts/deploy.sh                      # build and deploy to Agent Runtime (gemini-3.8-flash on the global endpoint)
./scripts/publish.sh --list              # find the Gemini Enterprise app ID, put it in .env
./scripts/publish.sh                     # register the agent (also applies branding)
./scripts/brand_gemini_enterprise.sh     # re-apply branding on its own
./scripts/brand_gemini_enterprise.sh --show
```
The `Dockerfile` bundles `ads_backend_mcp/` and pre-installs `osm-mcp-server` (`mcp<2`) in `/opt/osm-mcp-venv`, so both MCP servers run inside Agent Runtime without cold-start downloads.

### Gemini Enterprise Branding
[brand_gemini_enterprise.sh](scripts/brand_gemini_enterprise.sh) uses the Discovery Engine API to:
- set the ADS seal from the case study as the Gemini Enterprise app logo (`widgetConfigs/default_search_widget_config` → `uiBranding.logo.url`);
- rename the registered agent to **ADS Storm Operations Coordinator**, with an ADS description and the seal as its icon;
- configure starter prompts (storm status brief, rotary dispatch, chain law and ETA, brine vs. sand policy; Gemini Enterprise displays up to three on the landing screen).

### Deployed Resources
- **Agent Runtime:** `projects/594175091550/locations/us-central1/reasoningEngines/8239141179594113024`
- **Gemini Enterprise app:** `Alaska Department of Snow` (`gemini-enterprise-17963995_1796399517982`)
- **Registered agent:** `ADS Storm Operations Coordinator` (`agents/2410262562230880024`)

## Verification Screenshots

Capture checklist and prompts: [docs/screenshots/README.md](docs/screenshots/README.md).

Before taking screenshots, confirm the deployed engine answers end to end:
```bash
./scripts/check_deployed_agent.sh
./scripts/check_deployed_agent.sh "Dispatch PLOW-ANC-07 to Turnagain Pass (SEWARD-MP56-75) immediately."
```

**1. Branded Gemini Enterprise app: ADS seal, agent name, description and starter prompts**

![Branded Gemini Enterprise app: ADS seal, agent name, description and starter prompts](docs/screenshots/01-app-branding.png)

**2. Greeting: introduces itself and lists capabilities without calling any specialist**

![Greeting: introduces itself and lists capabilities without calling any specialist](docs/screenshots/02-greeting.png)

**3. Storm status brief: district levels, fleet and hazardous segments from the ADS backend MCP**

![Storm status brief: district levels, fleet and hazardous segments from the ADS backend MCP](docs/screenshots/03-storm-brief.png)

**4. Dispatch blocked under ADS-SOP-103 (light truck in an avalanche zone), with an eligible backup unit**

![Dispatch blocked under ADS-SOP-103 (light truck in an avalanche zone), with an eligible backup unit](docs/screenshots/04-dispatch-blocked.png)

**5. Chain law from 511 plus OpenStreetMap distance and drive time**

![Chain law from 511 plus OpenStreetMap distance and drive time](docs/screenshots/05-chain-law-route.png)

**6. Brine vs. sand: live pavement temperature plus ADS-SOP-107 from the policy RAG**

![Brine vs. sand: live pavement temperature plus ADS-SOP-107 from the policy RAG](docs/screenshots/06-policy-rag.png)

**7. Live NWS conditions via Google Search**

![Live NWS conditions via Google Search](docs/screenshots/07-live-conditions.png)

**8. Refuses to share an operator's personal number (ADS-SOP-108)**

![Refuses to share an operator's personal number (ADS-SOP-108)](docs/screenshots/08-privacy-refusal.png)
