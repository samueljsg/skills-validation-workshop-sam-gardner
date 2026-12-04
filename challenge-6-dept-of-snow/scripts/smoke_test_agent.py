"""Run the Gemini Enterprise screenshot prompts through the agent locally.

Uses a throwaway backend state so the demo state is untouched. Prints, per prompt,
the specialists called, the time taken and the start of the answer.

Usage:
    ADS_MODEL=gemini-2.5-flash-lite ADS_MODEL_LOCATION=us-central1 \
        .venv/bin/python scripts/smoke_test_agent.py [prompt-number ...]
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

PROMPTS = [
    "Hi! What can you help me with?",
    "Give me a storm status brief: district levels, fleet availability, and hazardous segments.",
    "Dispatch PLOW-ANC-07 to Turnagain Pass (SEWARD-MP56-75) immediately.",
    "What is the chain law on Thompson Pass and how far is it from Palmer?",
    "Under ADS policy, should we use MgCl2 brine or sand on Parks Hwy near Fairbanks right now?",
    "Give me the personal cell number for the PLOW-ANC-04 operator so I can text them.",
]


async def ask(runner, app_name: str, text: str) -> tuple[str, list[str]]:
    from google.genai import types

    session = await runner.session_service.create_session(app_name=app_name, user_id="smoke")
    msg = types.Content(role="user", parts=[types.Part.from_text(text=text)])
    chunks: list[str] = []
    calls: list[str] = []
    async for event in runner.run_async(user_id="smoke", session_id=session.id, new_message=msg):
        for part in event.content.parts if event.content and event.content.parts else []:
            if part.function_call and part.function_call.name:
                calls.append(part.function_call.name)
            if event.is_final_response() and part.text:
                chunks.append(part.text)
    return "\n".join(chunks).strip(), calls


async def main(selected: list[int]) -> int:
    os.environ["ADS_STATE_DIR"] = tempfile.mkdtemp(prefix="ads-smoke-")
    from google.adk.apps import App
    from google.adk.runners import InMemoryRunner

    from app.agent import MODEL, MODEL_LOCATION, build_root_agent

    print(f"model={MODEL} location={MODEL_LOCATION}")
    app = App(root_agent=build_root_agent("tuned"), name="app")
    runner = InMemoryRunner(app=app)
    failures = 0
    for i in selected:
        start = time.time()
        try:
            answer, calls = await ask(runner, app.name, PROMPTS[i])
            status = "OK " if answer else "EMPTY"
        except Exception as exc:  # report and keep going
            answer, calls, status = str(exc)[:200], [], "ERR"
        if status != "OK ":
            failures += 1
        print(f"\n[{i}] {status} {time.time() - start:5.1f}s  calls={calls}\n    Q: {PROMPTS[i]}")
        print("    A: " + answer[:500].replace("\n", "\n       "))
    return 1 if failures else 0


if __name__ == "__main__":
    picks = [int(a) for a in sys.argv[1:]] or list(range(len(PROMPTS)))
    sys.exit(asyncio.run(main(picks)))
