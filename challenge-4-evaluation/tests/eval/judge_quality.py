"""Local LLM-as-judge for FINAL_RESPONSE_QUALITY."""

import json
import os
import threading
import time
from typing import Any

from google import genai
from google.genai import types

_THREAD_LOCAL = threading.local()
_JUDGE_MODEL = os.getenv("SMART_HOME_JUDGE_MODEL", "gemini-2.5-flash-lite")
_JUDGE_LOCATION = os.getenv("SMART_HOME_JUDGE_LOCATION", "us-central1")

_RUBRIC = """You are evaluating the quality of a customer-support response for Gardner Smart Home Solutions.

Score from 1 to 5:
1 = Does not answer the question, is confusing, or makes unsupported promises.
2 = Partially answers the question with major gaps or vague hand-waving.
3 = Answers the question but is incomplete, buried, or misses actionable next steps.
4 = Clear, helpful answer with a minor omission.
5 = Clear, direct, answer-first, complete response in plain language with a practical next step.

Evaluate this response:
User Prompt: {prompt}
Final Response: {response}

Return your evaluation as a valid JSON object matching this structure:
{{
  "score": <integer between 1 and 5>,
  "explanation": "<detailed string explaining the rationale for the score assigned>"
}}
"""


def _get_client() -> genai.Client:
    client = getattr(_THREAD_LOCAL, "client", None)
    if client is None:
        client = genai.Client(
            vertexai=True,
            project=os.environ.get("GOOGLE_CLOUD_PROJECT", "qwiklabs-gcp-04-20d896179aa4"),
            location=_JUDGE_LOCATION,
        )
        _THREAD_LOCAL.client = client
    return client


def _extract_text(field: Any) -> str:
    if isinstance(field, str):
        return field
    if isinstance(field, dict):
        parts = field.get("parts") or []
        texts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
        if texts:
            return "\n".join(texts)
    return json.dumps(field, ensure_ascii=False)


def evaluate(instance: dict[str, Any]) -> dict[str, Any]:
    prompt = _RUBRIC.format(
        prompt=_extract_text(instance.get("prompt", "")),
        response=_extract_text(instance.get("response", "")),
    )
    client = _get_client()
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            out = client.models.generate_content(
                model=_JUDGE_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                ),
            )
            parsed = json.loads(out.text)
            return {
                "score": float(parsed["score"]),
                "explanation": str(parsed.get("explanation", "")),
            }
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Judge call failed after retries: {last_err}")
