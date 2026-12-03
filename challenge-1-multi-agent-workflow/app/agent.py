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

from typing import Any, Literal

from google.adk.agents import Agent
from google.adk.agents.context import Context
from google.adk.apps import App
from google.adk.events.event import Event
from google.adk.models import Gemini
from google.adk.workflow import START, Workflow
from google.genai import types
from pydantic import BaseModel

from app.tools import list_existing_automations, list_home_entities

MODEL = "gemini-3.8-flash"


class HomeAutomationState(BaseModel):
    """Shared session state passed across all workflow nodes."""

    phase: Literal["awaiting_request", "awaiting_approval", "completed"] = (
        "awaiting_request"
    )
    last_user_message: str = ""
    user_request: str = ""
    research_summary: str = ""
    draft_yaml: str = ""
    validation_report: str = ""
    refined_yaml: str = ""
    human_feedback: str = ""
    final_output: str = ""


model = Gemini(
    model=MODEL,
    retry_options=types.HttpRetryOptions(attempts=3),
)

research_agent = Agent(
    name="research_agent",
    model=model,
    tools=[list_home_entities, list_existing_automations],
    instruction="""You are a Home Assistant smart-home researcher.
First determine whether the user message is asking to create or modify a home automation.
If it is NOT a home automation request (for example, just a greeting or unrelated question), output exactly:
ASK_FOR_REQUEST: Please describe the home automation you want to build (for example: triggers, conditions, and actions).

If it IS a home automation request:
1. Call `list_home_entities` and `list_existing_automations` to inspect the home.
2. Return a concise bulleted research summary covering:
   - Matched entity IDs from the home registry
   - Missing devices/sensors or hardware notes (e.g., no obstruction sensor)
   - Relevant existing automations or modes (e.g., Guest Mode) that could conflict or should be respected
Keep it concise and factual.""",
    output_key="research_summary",
)

draft_agent = Agent(
    name="draft_agent",
    model=model,
    instruction="""You are a Home Assistant automation builder.
Draft an initial Home Assistant automation in YAML (`alias`, `description`, `trigger`, `condition`, `action`, `mode`) using the user's request and the matched entities from the research summary.
Use only entity IDs that exist in the research summary. Output clean YAML in a ```yaml code block.""",
    output_key="draft_yaml",
)

validator_agent = Agent(
    name="validator_agent",
    model=model,
    instruction="""You are a Home Assistant safety and conflict validator.
Review the draft YAML against the research summary and smart-home best practices.
Check for:
1. Safety hazards (e.g., auto-closing a garage door without an obstruction sensor, auto-unlocking doors on noisy presence triggers, disabling safety sensors).
2. Conflicts with existing automations or home modes (e.g., Guest Mode, Night Hallway Motion Light).
3. Edge cases (e.g., another household member like person.alex still home, unavailable sensor states, trigger loops).
4. Invalid or hallucinated entity IDs not present in the research summary.

Return a concise report starting with `STATUS: PASS` or `STATUS: ISSUES_FOUND`, followed by up to 5 short bullet points describing any issues and the exact fix required.""",
    output_key="validation_report",
)

refiner_agent = Agent(
    name="refiner_agent",
    model=model,
    instruction="""You are a Home Assistant automation refiner.
Address every issue raised in the validation report and produce an improved, safe, conflict-free Home Assistant automation.
Return:
1. A short bulleted list (2-4 bullets) of the safety/conflict refinements applied.
2. The complete refined Home Assistant YAML inside a ```yaml code block.""",
    output_key="refined_yaml",
)

revise_agent = Agent(
    name="revise_agent",
    model=model,
    instruction="""You revise Home Assistant automations using human feedback.
Incorporate the user's requested changes into the refined YAML while preserving valid entity IDs and important safety guards.
Return:
1. A short bulleted list (1-3 bullets) summarizing the changes made.
2. The updated Home Assistant YAML inside a ```yaml code block.""",
    output_key="refined_yaml",
)

finalize_agent = Agent(
    name="finalize_agent",
    model=model,
    instruction="""You are a Home Assistant deployment specialist.
The user approved the refined automation. Produce a clean, concise final package with two sections:
1. **Final Home Assistant YAML** (the approved ```yaml code block, ready to paste into `automations.yaml`)
2. **Verification Checklist** (3 short bullets describing how to test the trigger, guard conditions, and edge cases in Home Assistant).""",
    output_key="final_output",
)


def extract_text(node_input: Any) -> str:
    """Extract plain text from either a string or types.Content."""
    if isinstance(node_input, str):
        return node_input.strip()
    if isinstance(node_input, types.Content) and node_input.parts:
        return " ".join(part.text for part in node_input.parts if part.text).strip()
    return str(node_input or "").strip()


def to_model_text(text: str) -> types.Content:
    return types.Content(role="model", parts=[types.Part.from_text(text=text)])


def route_entry(node_input: Any, ctx: Context) -> Event:
    message = extract_text(node_input)
    phase = ctx.state.get("phase", "awaiting_request")

    if phase == "awaiting_approval":
        return Event(
            output=message,
            route="process_approval",
            state={"last_user_message": message},
        )

    return Event(
        output=message,
        route="collect_request",
        state={
            "last_user_message": message,
            "user_request": message,
            "phase": "awaiting_request",
            "research_summary": "",
            "draft_yaml": "",
            "validation_report": "",
            "refined_yaml": "",
            "human_feedback": "",
            "final_output": "",
        },
    )


def prepare_research_prompt(ctx: Context) -> str:
    user_message = ctx.state.get("last_user_message", "").strip()
    if not user_message:
        return "No home automation request provided."
    return f"User home automation request:\n{user_message}"


def route_after_research(ctx: Context) -> Event:
    research_summary = (ctx.state.get("research_summary", "") or "").strip()
    if research_summary.startswith("ASK_FOR_REQUEST:"):
        prompt = (
            research_summary.split(":", 1)[1].strip()
            or "Please describe the home automation you want to build."
        )
        return Event(content=to_model_text(prompt))
    return Event(output=research_summary, route="continue")


def prepare_draft_prompt(ctx: Context) -> str:
    return (
        "Create an initial Home Assistant YAML automation.\n\n"
        f"User request:\n{ctx.state.get('user_request', '')}\n\n"
        f"Home research summary:\n{ctx.state.get('research_summary', '')}"
    )


def prepare_validation_prompt(ctx: Context) -> str:
    return (
        "Validate this draft Home Assistant automation for safety, conflicts, and edge cases.\n\n"
        f"User request:\n{ctx.state.get('user_request', '')}\n\n"
        f"Home research summary:\n{ctx.state.get('research_summary', '')}\n\n"
        f"Draft YAML:\n{ctx.state.get('draft_yaml', '')}"
    )


def prepare_refine_prompt(ctx: Context) -> str:
    return (
        "Refine the draft Home Assistant automation to resolve all validation findings.\n\n"
        f"User request:\n{ctx.state.get('user_request', '')}\n\n"
        f"Home research summary:\n{ctx.state.get('research_summary', '')}\n\n"
        f"Draft YAML:\n{ctx.state.get('draft_yaml', '')}\n\n"
        f"Validation report:\n{ctx.state.get('validation_report', '')}"
    )


def request_human_approval(ctx: Context) -> Event:
    validation_report = ctx.state.get("validation_report", "")
    refined_yaml = ctx.state.get("refined_yaml", "")
    message = (
        "### Validation Summary\n"
        f"{validation_report}\n\n"
        "### Proposed Home Assistant Automation\n"
        f"{refined_yaml}\n\n"
        "---\n"
        "**Does this automation look adequate?** Reply `APPROVE` to finalize it, "
        "or reply with any changes you'd like me to make."
    )
    return Event(
        content=to_model_text(message),
        output=message,
        state={"phase": "awaiting_approval"},
    )


def route_approval_decision(ctx: Context) -> Event:
    decision = ctx.state.get("last_user_message", "").strip()
    if decision.lower() in {"approve", "approved", "yes", "looks good", "lgtm"}:
        return Event(output=decision, route="approve")
    return Event(
        output=decision,
        route="revise",
        state={"human_feedback": decision},
    )


def prepare_revision_prompt(ctx: Context) -> str:
    return (
        "Revise the Home Assistant automation using the user's feedback.\n\n"
        f"Original request:\n{ctx.state.get('user_request', '')}\n\n"
        f"Home research summary:\n{ctx.state.get('research_summary', '')}\n\n"
        f"Current refined automation:\n{ctx.state.get('refined_yaml', '')}\n\n"
        f"User feedback:\n{ctx.state.get('human_feedback', '')}"
    )


def prepare_finalize_prompt(ctx: Context) -> str:
    return (
        "Produce the final Home Assistant YAML and verification checklist for this approved automation.\n\n"
        f"User request:\n{ctx.state.get('user_request', '')}\n\n"
        f"Approved automation:\n{ctx.state.get('refined_yaml', '')}"
    )


def complete_workflow(ctx: Context) -> Event:
    final_output = ctx.state.get("final_output", "")
    message = (
        f"{final_output}\n\n"
        "---\n"
        "Automation finalized! Send another smart-home automation idea anytime to start a new workflow."
    )
    return Event(
        content=to_model_text(message),
        output=message,
        state={"phase": "completed"},
    )


root_agent = Workflow(
    # Keep in sync with agents-cli-manifest.yaml: agents-cli derives this name
    # from the project `name:` recorded there, and telemetry reports it as
    # gen_ai.agent.name.
    name="challenge_1",
    description=(
        "Multi-agent Home Assistant automation workflow that researches home "
        "entities, drafts YAML, validates safety/conflicts, refines the "
        "automation, and asks for human approval."
    ),
    state_schema=HomeAutomationState,
    edges=[
        (
            START,
            route_entry,
            {
                "collect_request": prepare_research_prompt,
                "process_approval": route_approval_decision,
            },
        ),
        (
            prepare_research_prompt,
            research_agent,
            route_after_research,
            {
                "continue": prepare_draft_prompt,
            },
        ),
        (
            prepare_draft_prompt,
            draft_agent,
            prepare_validation_prompt,
            validator_agent,
            prepare_refine_prompt,
            refiner_agent,
            request_human_approval,
        ),
        (
            route_approval_decision,
            {
                "approve": prepare_finalize_prompt,
                "revise": prepare_revision_prompt,
            },
        ),
        (prepare_finalize_prompt, finalize_agent, complete_workflow),
        (prepare_revision_prompt, revise_agent, request_human_approval),
    ],
)

app = App(
    root_agent=root_agent,
    name="app",
)
