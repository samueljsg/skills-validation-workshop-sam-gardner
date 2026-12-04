# Challenge 5: Deploying an Agent to Gemini Enterprise

A self-contained Google ADK v2 agent (**Gardner Smart Home Solutions Assistant**) configured for **Agent Runtime (Agent Platform)** deployment and **Gemini Enterprise** registration, with fully configurable GCP project settings.

## Overview
- **Agent:** `app/agent.py` (`challenge_5_deployment`) — smart-home advisor grounded in built-in `google_search` for product compatibility, firmware updates, troubleshooting, and up-to-date facts.
- **Deployment Target:** Agent Runtime (`agent_runtime`) via `agents-cli deploy`.
- **Registration Mode:** Native ADK registration (`agents-cli publish gemini-enterprise`) auto-detected from `deployment_metadata.json`.
- **Configurable GCP Project:** No project IDs are hardcoded. Switching to a new GCP project only requires updating `.env` and `gcloud config set project`.

## Prerequisites
- `uv` and `agents-cli` (`uv tool install google-agents-cli`)
- `gcloud` authenticated (`gcloud auth login` + `gcloud auth application-default login`)
- A Gemini Enterprise app created in your target Google Cloud project

## 1) Configure Environment (Configurable Project ID)

```bash
cd challenge-5-deployment
cp .env.example .env
```

Edit `.env` and set your target `GOOGLE_CLOUD_PROJECT` (and `DEPLOY_REGION` if different from `us-central1`):

```bash
gcloud config set project <YOUR_PROJECT_ID>
gcloud auth application-default set-quota-project <YOUR_PROJECT_ID>
```

## 2) Install Dependencies & Verify Locally

```bash
agents-cli install
uv run pytest tests/unit
agents-cli run "What is the latest Matter smart home specification version?"
```

Optional interactive local playground:
```bash
agents-cli playground
```

## 3) Deploy to Agent Platform (Agent Runtime)

```bash
./scripts/deploy.sh
```

> **Switching GCP projects?** Run `./scripts/deploy.sh --fresh` to clear any previous `deployment_metadata.json` before deploying to the new project.
>
> Agent Runtime deploys typically take 5–10 minutes. You can also run `./scripts/deploy.sh --no-wait` and check progress with `./scripts/deploy.sh --status`.

## 4) Register with Gemini Enterprise

1. Create a Gemini Enterprise app in **Google Cloud Console → Gemini Enterprise → Apps** (if one does not exist yet).
2. List available Gemini Enterprise apps to find the full resource name:
   ```bash
   ./scripts/publish.sh --list
   ```
3. Set `GEMINI_ENTERPRISE_APP_ID` in `.env` (format: `projects/<PROJECT_NUMBER>/locations/global/collections/default_collection/engines/<APP_ID>`).
4. Register the deployed agent:
   ```bash
   ./scripts/publish.sh
   ```

## Verification Screenshots

### 1. Google Cloud Console — Agent Deployed on Agent Runtime
![Cloud Console Agent Runtime Deployment](docs/console-agent-runtime-deployment.jpg)

### 2. Google Cloud Console — Gemini Enterprise App
![Cloud Console Gemini Enterprise App](docs/console-gemini-enterprise-app.jpg)

### 3. Google Cloud Console — Agent Registered in Gemini Enterprise
![Cloud Console Gemini Enterprise Registered Agent](docs/console-gemini-enterprise-registered-agent.jpg)

### 4. Gemini Enterprise Workspace — Gardner Smart Home Assistant Selected
![Gemini Enterprise Agent Landing](docs/gemini-enterprise-agent-landing.png)

### 5. Gemini Enterprise Workspace — Live Custom-Agent & Search-Grounded Response
![Gemini Enterprise Workspace Chat](docs/gemini-enterprise-workspace-chat.jpg)
