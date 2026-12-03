# Challenge 2: Gardner Smart Home RAG + Google Search Agent

A multi-agent system built with Google ADK v2 that combines a **Vertex AI Search (Discovery Engine) RAG datastore** over private smart-home documentation with **live Google Search**, orchestrated by a routing root agent.

## Case Study: Gardner Smart Home

Extends the Challenge 1 Home Assistant smart home for **Sam and Lauren** (`person.sam`, `person.lauren`) into a complete 2-story, 2,400 sq ft model smart home with **65+ realistic Home Assistant entities** across:

- **Outdoor & Landscape Lighting (6):** `light.front_porch`, `light.garage_coach_lights`, `light.driveway_floodlight`, `light.back_patio_string`, `light.deck_step_lights`, `light.landscape_pathway`
- **Indoor Lighting (13):** Lutron Caseta dimmers/switches and Zigbee accent lights across 1st floor, 2nd floor, and garage
- **Security, Access, Covers & Cameras (15):** `lock.front_door` (Schlage Encode Plus), `lock.back_door` & `lock.garage_entry_door` (Yale Assure Lock 2), `cover.garage_door` (Chamberlain + ratgdo — *no optical obstruction sensor*), Lutron Serena shades, Konnected alarm panel, contact/motion/smoke sensors, and PoE Reolink cameras
- **HVAC, Fans & Air Quality (9):** `climate.main_thermostat` (Ecobee Premium + Carrier heat pump), `climate.office_minisplit` (Mitsubishi via ESPHome), ceiling/exhaust fans, basement dehumidifier
- **Electrical, Solar & EV (4):** 200A breaker panel map, 8.4 kW Enphase IQ8M solar array, Emporia Vue 3 monitor, Tesla Wall Connector Gen 3 (60A breaker #14/#16, off-peak schedule)
- **Plumbing, Appliances, Yard & Media (15):** Moen Flo main water shutoff, 4 Aqara leak sensors, Rheem heat-pump water heater, Rachio 3 4-zone irrigation, washer/dryer power monitors, Roborock vacuum, LG TV/Apple TV, Sonos speaker
- **Operations & Governance:** Light home network & static IPs, Zigbee/Z-Wave/Thread hubs, nightly backups, active automations, Guest Handbook, maintenance schedule, warranties, and troubleshooting runbooks (`rag-data-store/gardner-smart-home/`, 25 documents)

## Agent Architecture (`smart_home_agent/agent.py`)

- **Root Agent (`smart_home_assistant`):** Routes requests to specialist agents wrapped in `AgentTool` (avoiding ADK built-in tool delegation limits), supporting private-only, web-only, and hybrid multi-tool queries.
- **Private RAG Specialist (`smart_home_private_docs_subagent`):** Uses `VertexAiSearchTool` against the `gardner-smart-home` Discovery Engine datastore.
- **Live Web Specialist (`smart_home_web_search_subagent`):** Uses ADK's built-in `google_search` tool for up-to-date public information.

## Setup & Provisioning

### 1. Provision the RAG Datastore
Option A — Quick script (`gcloud` + Discovery Engine REST API):
```bash
cd challenge-2-rag
./scripts/setup_datastore.sh <YOUR_GCP_PROJECT_ID>
```

Option B — Terraform IaC (reference stack):
```bash
cd challenge-2-rag/terraform
terraform init
terraform apply -var="project_id=<YOUR_GCP_PROJECT_ID>"
```

### 2. Install & Run with `agents-cli`
```bash
cd challenge-2-rag
agents-cli install

export GOOGLE_GENAI_USE_VERTEXAI=true
export GOOGLE_CLOUD_PROJECT=<YOUR_GCP_PROJECT_ID>
export GOOGLE_CLOUD_LOCATION=global
export DISCOVERY_ENGINE_DATASTORE_FULL_NAME="projects/<YOUR_GCP_PROJECT_ID>/locations/global/collections/default_collection/dataStores/gardner-smart-home"

agents-cli playground
```

## Demo Scenarios

### 1. Private RAG Query (House-Specific Knowledge)
```bash
agents-cli run "What outdoor lights do we have, what circuit breakers are they on, and what happens when driveway motion triggers at night?" --app-name smart_home_agent
```

### 2. Private RAG Query (Safety & Troubleshooting)
```bash
agents-cli run "Why shouldn't we auto-close the garage door unattended, and how do I troubleshoot it if ratgdo goes offline?" --app-name smart_home_agent
```

### 3. Live Google Search Query (Current Public Information)
```bash
agents-cli run "What are the latest Home Assistant release highlights and recent Matter or Zigbee2MQTT updates?" --app-name smart_home_agent
```

### 4. Hybrid Query (Private RAG + Live Google Search)
```bash
agents-cli run "What model smart lock is on our front door, what batteries does it take, and are there any recent firmware or Matter-over-Thread notes for that model online?" --app-name smart_home_agent
```

## Playground Verification Screenshots

### 1. Private RAG Query (`smart_home_private_docs_subagent`)
![ADK Playground Private RAG Query](docs/playground-private-rag.jpg)

### 2. Hybrid Query — Private RAG + Live Google Search (Both Sub-Agents)
![ADK Playground Hybrid RAG and Google Search Query](docs/playground-hybrid-rag-and-search.jpg)

### 3. Live Google Search Query (`smart_home_web_search_subagent`)
![ADK Playground Live Google Search Query](docs/playground-web-search.jpg)
