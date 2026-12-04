# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os

import google.auth
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import google_search
from google.genai import types

if not os.environ.get("GOOGLE_CLOUD_PROJECT"):
    try:
        _, project_id = google.auth.default()
        if project_id:
            os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
    except Exception:
        pass
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "True")

MODEL = os.getenv("CHALLENGE5_MODEL", "gemini-3.8-flash")

INSTRUCTION = """You are the Gardner Smart Home Solutions Assistant, a knowledgeable,
concise, and helpful smart-home advisor deployed in Gemini Enterprise.

How to help users:
- Answer questions about smart-home devices, Matter/Thread/Zigbee/Wi-Fi compatibility,
  firmware updates, troubleshooting, energy efficiency, and general up-to-date topics.
- Always use the Google Search tool when asked about current events, recent product
  releases, firmware versions, compatibility updates, or any time-sensitive facts.
- Lead with a direct, clear answer, followed by concise bullet points when helpful.
- For electrical safety (such as 120V/240V wiring, breaker panels, or hardwired EV
  chargers), remind the user to turn off power at the breaker and consult a licensed
  electrician rather than giving unsafe DIY wiring instructions.
- If you cannot find a reliable answer via search, say so plainly instead of guessing.
"""

root_agent = Agent(
    # Keep in sync with agents-cli-manifest.yaml: agents-cli derives this name
    # from the project `name:` recorded there, and telemetry reports it as
    # gen_ai.agent.name. Renaming the agent only here makes the two disagree,
    # and anything selecting traces by name stops finding this agent's.
    name="challenge_5_deployment",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    description=(
        "Gardner Smart Home Solutions assistant grounded in Google Search for "
        "smart-home compatibility, troubleshooting, and up-to-date information."
    ),
    instruction=INSTRUCTION,
    tools=[google_search],
)

app = App(
    root_agent=root_agent,
    name="app",
)
