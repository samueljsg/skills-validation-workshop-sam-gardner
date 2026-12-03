# Challenge 1: Home Assistant Multi-Agent Workflow

A multi-agent system built with Google ADK v2 `Workflow` that turns plain-English smart-home requests into validated, conflict-free **Home Assistant YAML** automations with a human-in-the-loop approval and revision cycle.

![ADK Playground running the Home Assistant multi-agent workflow](docs/playground-demo.png)

## Workflow Architecture

Shared Pydantic session state (`HomeAutomationState`) is passed across every node:

1. **Entry Router (`route_entry`)** — Routes new requests into the pipeline, or routes follow-up replies into the approval/revision loop when `phase == "awaiting_approval"`.
2. **Researcher (`research_agent`)** — Calls `list_home_entities` and `list_existing_automations` (`app/tools.py`) to map the request to real Home Assistant entity IDs, hardware notes, and existing automations.
3. **Draft Builder (`draft_agent`)** — Generates an initial Home Assistant YAML automation from the research summary.
4. **Safety & Conflict Validator (`validator_agent`)** — Checks for safety hazards (e.g., auto-closing a garage door without an obstruction sensor), conflicts with existing automations (`Guest Mode Override`, `Night Hallway Motion Light`), edge cases (another person still home), and invalid entity IDs.
5. **Refiner (`refiner_agent`)** — Resolves all validation issues and outputs the improved YAML + summary of fixes.
6. **Human Approval & Revision Loop (`request_human_approval` / `revise_agent` / `finalize_agent`)** — Asks whether the automation is adequate. Reply `APPROVE` to generate the final YAML + verification checklist, or reply with feedback to revise.

## Quick Start

```bash
cd challenge-1-multi-agent-workflow
agents-cli install
agents-cli playground
```

Or run a quick one-shot CLI test:

```bash
agents-cli run "If the garage door is left open for 15 minutes after 10pm, close it, lock the front door, and turn off all lights."
```

## Demo Scenarios

### Scenario 1: Safety & Conflict Validation + Approval
1. Send:
   `If the garage door is left open for 15 minutes after 10pm, close it, lock the front door, and turn off all lights.`
2. Observe the workflow research entities, flag the missing garage obstruction sensor and Guest Mode / hallway light conflicts, and refine the YAML.
3. Reply: `APPROVE`
4. Receive the final `automations.yaml` snippet and verification checklist.

### Scenario 2: Human Revision Loop
1. Send:
   `When I leave home after sunset, turn off all lights, set the thermostat to 62, and arm the alarm.`
2. Review the refined YAML (which guards for `person.alex` and `input_boolean.guest_mode`).
3. Reply with feedback:
   `Also send a push notification to my phone and wait 5 minutes before arming the alarm.`
4. Review the updated YAML, then reply `APPROVE`.
