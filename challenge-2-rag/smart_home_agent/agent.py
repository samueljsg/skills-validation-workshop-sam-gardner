"""Gardner Smart Home RAG + Google Search multi-agent system."""

import os

import google.auth
from google.adk.agents import LlmAgent
from google.adk.tools import VertexAiSearchTool, google_search
from google.adk.tools.agent_tool import AgentTool

if not os.environ.get("GOOGLE_CLOUD_PROJECT"):
    _, project_id = google.auth.default()
    if project_id:
        os.environ["GOOGLE_CLOUD_PROJECT"] = project_id

os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "True")

MODEL = os.getenv("SMART_HOME_MODEL", "gemini-3.8-flash")
DEFAULT_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "qwiklabs-gcp-04-20d896179aa4")
DISCOVERY_ENGINE_DATASTORE_FULL_NAME = os.getenv(
    "DISCOVERY_ENGINE_DATASTORE_FULL_NAME",
    f"projects/{DEFAULT_PROJECT}/locations/global/collections/default_collection/dataStores/gardner-smart-home",
)

private_docs_subagent = LlmAgent(
    name="smart_home_private_docs_subagent",
    model=MODEL,
    description=(
        "Searches the Gardner Smart Home private Discovery Engine datastore "
        "for Sam and Lauren's Home Assistant entities, indoor/outdoor lighting, "
        "locks, garage/ratgdo safety rules, HVAC, solar/EV, breaker panel, "
        "plumbing, Wi-Fi/static IPs, automations, guest rules, warranties, and runbooks."
    ),
    instruction="""
You are the private knowledge specialist for Sam and Lauren's Gardner Smart Home.
Always use the Vertex AI Search datastore tool to answer questions using the private home documentation.
Be specific: include exact Home Assistant entity IDs, breaker numbers, static IPs, hardware models, schedules, or safety rules when present in the retrieved documents.
If the datastore does not contain the answer, clearly state that it was not found in the private Gardner Smart Home documentation.
""",
    tools=[VertexAiSearchTool(data_store_id=DISCOVERY_ENGINE_DATASTORE_FULL_NAME)],
)

web_search_subagent = LlmAgent(
    name="smart_home_web_search_subagent",
    model=MODEL,
    description=(
        "Searches the live web via Google Search for up-to-date public information "
        "such as Home Assistant releases, firmware updates, product recalls, pricing, "
        "smart-home protocol standards, or current weather/advisories."
    ),
    instruction="""
You are the live web research specialist for a smart-home assistant.
Use Google Search to retrieve accurate, up-to-date public information and summarize findings concisely with clear source references.
""",
    tools=[google_search],
)

root_agent = LlmAgent(
    name="smart_home_assistant",
    model=MODEL,
    description=(
        "Routes Gardner Smart Home questions to the private RAG datastore, "
        "live Google Search, or both for hybrid queries."
    ),
    instruction="""
You are the Gardner Smart Home Assistant for Sam and Lauren.
You have two specialist tools:
1. `smart_home_private_docs_subagent` — for anything specific to Sam and Lauren's house (Home Assistant entities, indoor/outdoor lights, locks, garage door/ratgdo, HVAC, breaker panel, solar/EV, plumbing/leaks, Wi-Fi/IPs, automations, guest handbook, maintenance, warranties, and troubleshooting runbooks).
2. `smart_home_web_search_subagent` — for live public information (latest Home Assistant release notes or breaking changes, vendor firmware updates, product recalls, replacement filter/bulb pricing, or current weather/news).

Routing rules:
- For questions about the house's setup, devices, rules, or entities, call `smart_home_private_docs_subagent`.
- For questions about current public/external information, call `smart_home_web_search_subagent`.
- For hybrid questions (for example, checking what hardware model is installed in the house AND looking up current firmware, reviews, recalls, or replacement pricing), call `smart_home_private_docs_subagent` FIRST to get the exact house details, then call `smart_home_web_search_subagent` with those details, and synthesize a clear combined answer.
- If unsure whether the answer is in private docs, try `smart_home_private_docs_subagent` first, then fall back to `smart_home_web_search_subagent` if needed.
- Briefly note which source(s) you used (Private Smart Home Docs and/or Google Search).
""",
    tools=[
        AgentTool(agent=private_docs_subagent),
        AgentTool(agent=web_search_subagent),
    ],
)
