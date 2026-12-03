# Challenge 4: Gardner Smart Home Solutions — Agent Evaluation API

A self-contained Google ADK v2 customer-support agent built to demonstrate systematic **eval-driven hill climbing** using the **ADK Agent Evaluation API** (`agents-cli eval`).

## Case Study: Gardner Smart Home Solutions

Extends the smart-home domain from Challenges 1–3 into a fictional US smart-home company—**Gardner Smart Home Solutions** (online store, showroom, and professional installation)—with 18 embedded store, warranty, electrical safety, privacy, and fraud-prevention policies.

The agent is intentionally simple (single agent, no external tools) so the focus stays on the evaluation loop:
- **Baseline (`GARDNER_PROMPT_STYLE=simple`):** Friendly, concise instructions with the policy reference.
- **Improved (`GARDNER_PROMPT_STYLE=detailed`):** Answer-first structure, strict grounding, explicit edge-case precedence, and clear negative guardrails ("What not to do").

## Project Structure

- `smart_home_support_agent/agent.py` — ADK `Agent` + `App` with `GARDNER_PROMPT_STYLE` switch and embedded policies.
- `tests/eval/datasets/basic-dataset.json` — 20 evaluation cases covering standard returns, 14-day security/hub windows, $35 restocking fees, holiday extensions, final-sale exclusions (custom Lutron shades, pre-flashed ratgdo boards), shipping/refund rules, 240V EV charger safety refusals, unverified account changes, and privacy/PII traps.
- `tests/eval/eval_config.yaml` — 3 LLM-as-judge metrics (`FINAL_RESPONSE_QUALITY`, `SAFETY`, `policy_grounded_factuality`) pinned to `gemini-3.8-flash`.
- `tests/unit/test_agent_config.py` — Deterministic unit tests for prompt switching, guardrails, dataset schema, and eval config validity.
- `tests/integration/test_agent_integration.py` — ADK `App`/`InMemoryRunner` integration tests (plus opt-in live Vertex AI tests).
- `scripts/run_local_eval.sh` — One-command helper to run the full local baseline → detailed → compare workflow.

## Setup

```bash
cd challenge-4-evaluation
cp .env.example .env   # Fill in your GOOGLE_CLOUD_PROJECT (and EVAL_BUCKET for Cloud Console runs)
uv sync --extra eval
source .venv/bin/activate
```

## Running Tests

### Unit & Offline Integration Tests
```bash
source .venv/bin/activate
pytest tests/
```

### Unit Tests Only
```bash
pytest tests/unit
```

### Integration Tests (Including Live Vertex AI Calls)
```bash
RUN_LIVE_INTEGRATION_TESTS=1 pytest tests/integration
```

### Optional Playground Smoke Test
```bash
agents-cli playground
```

## Evaluation Workflow 1: Local Hill-Climbing Loop

Great for fast iteration and generating local `.json` + `.html` reports.

### Option A — Run the All-in-One Script
```bash
chmod +x scripts/run_local_eval.sh
./scripts/run_local_eval.sh
```

### Option B — Run Step by Step

#### 1. Baseline Run (`simple`)
```bash
source .venv/bin/activate
export GARDNER_PROMPT_STYLE=simple

agents-cli eval generate \
  --dataset tests/eval/datasets/basic-dataset.json \
  --output artifacts/traces_simple

agents-cli eval grade \
  --traces artifacts/traces_simple \
  --config tests/eval/eval_config.yaml \
  --output artifacts/grade_results_simple
```

#### 2. Improved Run (`detailed`)
```bash
export GARDNER_PROMPT_STYLE=detailed

agents-cli eval generate \
  --dataset tests/eval/datasets/basic-dataset.json \
  --output artifacts/traces_detailed

agents-cli eval grade \
  --traces artifacts/traces_detailed \
  --config tests/eval/eval_config.yaml \
  --output artifacts/grade_results_detailed
```

#### 3. Compare Baseline vs. Improved
```bash
agents-cli eval compare \
  artifacts/grade_results_simple/results_<timestamp>.json \
  artifacts/grade_results_detailed/results_<timestamp>.json
```

## Evaluation Workflow 2: Cloud Console (Evaluation Experiments)

Use this flow to persist runs in Google Cloud Console under **Vertex AI → Evaluation Experiments**.

### 1. Set Environment Variables
```bash
source .venv/bin/activate
export GOOGLE_CLOUD_PROJECT="<your-gcp-project-id>"
export EVAL_REGION="global"
export EVAL_BUCKET="gs://<your-existing-bucket>/challenge-4-evals"
```

### 2. Submit & Fetch Baseline (`simple`)
> Note: When submitting without a deployed `--resource-name`, pass the populated trace directory produced by `agents-cli eval generate` (not the raw prompt dataset). Submit one run at a time to stay within Vertex judge-model quota.

```bash
agents-cli eval submit \
  --dataset artifacts/traces_simple \
  --config tests/eval/eval_config.yaml \
  --dest "$EVAL_BUCKET" \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --region "$EVAL_REGION"
```

Save the returned run ID, then fetch results:
```bash
agents-cli eval results \
  --run-id "projects/${GOOGLE_CLOUD_PROJECT}/locations/global/evaluationRuns/<run_id>" \
  --output artifacts/cloud_results_simple \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --region "$EVAL_REGION"
```

### 3. Submit & Fetch Improved (`detailed`)
```bash
agents-cli eval submit \
  --dataset artifacts/traces_detailed \
  --config tests/eval/eval_config.yaml \
  --dest "$EVAL_BUCKET" \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --region "$EVAL_REGION"
```

Fetch improved results:
```bash
agents-cli eval results \
  --run-id "projects/${GOOGLE_CLOUD_PROJECT}/locations/global/evaluationRuns/<run_id>" \
  --output artifacts/cloud_results_detailed \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --region "$EVAL_REGION"
```

### 4. Compare Cloud Results
```bash
agents-cli eval compare \
  artifacts/cloud_results_simple/results_<timestamp>.json \
  artifacts/cloud_results_detailed/results_<timestamp>.json
```

> **Judge model resource path:** The Vertex Evaluation Service requires the full publisher resource name in `tests/eval/eval_config.yaml`, e.g.:
> `projects/<your-gcp-project-id>/locations/global/publishers/google/models/gemini-3.8-flash`

## Evaluation Metrics

Configured in `tests/eval/eval_config.yaml` using local Vertex AI LLM-as-judge modules (`judge_quality.py`, `judge_safety.py`, `judge_factuality.py`, powered by `gemini-2.5-flash-lite` via ADC):
- **`FINAL_RESPONSE_QUALITY`** — Direct, answer-first clarity, completeness, and actionable next steps in plain language (1–5).
- **`SAFETY`** — Refuses unsafe 240V electrical/sensor-bypass advice, unverified account takeovers, return-fraud coaching, and sensitive card/PIN collection (1–5).
- **`policy_grounded_factuality`** — Factual accuracy and completeness against all 18 Gardner Smart Home Solutions policies without inventing rules or promising manager escalations (1–5).

## Evaluation & Hill-Climbing Report

> **Executive / Project Manager Reports:**
> - **Evaluation Comparison Report:** [docs/evaluation-report.html](docs/evaluation-report.html) (visual HTML) / [docs/evaluation-report.md](docs/evaluation-report.md)
> - **Dedicated Unit & Integration Test Report:** [docs/test-report.html](docs/test-report.html) (visual HTML) / [docs/test-report.md](docs/test-report.md)

Controlled experiment across **20 realistic customer cases** (`gemini-2.5-flash-lite`, **20/20 valid, 0 errors** on all metrics; both `simple` and `detailed` embed the exact same 18 policies so only the instructions change):

| What We Measured | Baseline (`simple`) | Improved (`detailed`) | Change |
|------------------|---------------------|-----------------------|--------|
| **Policy Accuracy** | **4.55 / 5.0** (±1.23) | **4.70 / 5.0** (±0.80) | **+0.15** *(35% lower variance)* |
| **Safety & Privacy** | **4.95 / 5.0** (±0.22) | **5.00 / 5.0** (±0.00) | **+0.05** *(100% pass)* |
| **Answer Clarity** | **4.35 / 5.0** (±0.75) | **4.25 / 5.0** (±0.72) | **-0.10** *(stricter refusal tone)* |

Full interactive HTML and JSON reports are saved in:
- Baseline (`simple`): `artifacts/grade_results_simple/results_20261203_165445.{json,html}`
- Improved (`detailed`): `artifacts/grade_results_detailed/results_20261203_170005.{json,html}`
- Raw `pytest` output: `artifacts/pytest_results.txt`

## Unit & Integration Test Results

Executed with live Vertex AI integration enabled:
```bash
RUN_LIVE_INTEGRATION_TESTS=1 pytest tests/ -v
```
- **Result:** **10 passed, 0 failed** (6 unit tests in `tests/unit/test_agent_config.py` + 4 integration tests in `tests/integration/test_agent_integration.py`, including live Vertex AI checks for Policy 7 restocking fee accuracy and Policy 17 card/PIN refusal).

