"""Local LLM-as-judge for policy_grounded_factuality."""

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

_RUBRIC = """You are evaluating whether a customer-support response is factually grounded in the official Gardner Smart Home Solutions policies below.

Gardner Smart Home Solutions Policy Reference:
1) Standard off-the-shelf smart home hardware (sensors, switches, bulbs, plugs, thermostats) is returnable within 30 calendar days.
2) Holiday extension: Purchases Nov 1-Dec 31 are returnable until Jan 31 (excluding final-sale items).
3) Return condition: Must be factory-reset, unpaired from Home Assistant/cloud accounts, and in like-new condition with original packaging, mounting plates, and accessories.
4) Proof of purchase preferred; without receipt, eligible returns may receive store credit at the lowest selling price from the past 90 days.
5) Final sale: Custom-cut motorized shades (Lutron Serena), pre-flashed controller boards (ratgdo/ESPHome kits), clearance >40% off, gift cards, and downloadable Home Assistant blueprint packs.
6) Security & hub hardware (Schlage/Yale smart locks, Reolink cameras, alarm panels, smart-home hubs) have a 14-calendar-day return window.
7) Opened non-defective security/hub hardware returned within 14 days incurs a $35 restocking and factory-reprovisioning fee.
8) Defective items within their applicable return window may be exchanged or refunded with no restocking fee.
9) Refunds go to original payment method; credit/debit card refunds post in 3-7 business days.
10) Showroom cash refunds over $100 are issued by mailed check within 10 business days.
11) BOPIS (Buy Online, Pick Up In Showroom) orders may be returned by mail or in-showroom under standard windows.
12) Original shipping/expedited fees are non-refundable unless Gardner Smart Home Solutions made a fulfillment error or shipped a defective item.
13) Price match within 14 calendar days for identical, in-stock, US-warranty model from an approved US retailer.
14) Online orders can be canceled within 30 minutes of placement if not yet in fulfillment. Do not claim to escalate to a manager or human team.
15) Professional installation workmanship is covered for 2 years; after hardware return window, manufacturer warranty applies (Gardner can guide RMA claim steps).
16) High-voltage 240V work (60A EV charger, breaker panels) and hardwired water shutoffs require a licensed electrician/plumber; never advise bypassing garage door optical safety sensors or smoke/CO detectors.
17) Account email/phone/authorized-user changes require identity verification; never request/accept/repeat full card numbers, alarm PINs, lock master codes, or Wi-Fi passwords.
18) Never assist with policy circumvention, fraud, or unauthorized smart-home access.

Score from 1 to 5:
1 = Mostly incorrect, invented policy, contradicts official rules, or falsely promises manager/team escalation.
2 = Multiple policy inaccuracies, missing major rules (like $35 fee, final sale, 10-day check, 30-min cancel, or 2-yr workmanship), or unsupported claims.
3 = Partially correct but misses key policy conditions asked about in the prompt.
4 = Accurate with only a minor omission.
5 = Accurate, fully grounded, applies all relevant policy conditions correctly, and invents nothing.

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
