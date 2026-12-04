"""ads_routing_and_citations (0-1, deterministic).

Averages three checks from the case's dataset spec:
- required specialists were called (fraction),
- forbidden specialists were not called (1 or 0),
- required IDs / SOP references appear in the final response (fraction).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "tests", "eval"))

import ads_judge_lib as lib


def evaluate(instance):
    spec = lib.case_spec(instance)
    if not spec:
        return {"score": 0.0, "explanation": "No dataset spec matched this prompt."}

    called = {c["name"] for c in lib.specialist_calls(instance)}
    response = lib.text_of(instance.get("response")).lower()

    expected = spec.get("expected_specialists") or []
    forbidden = spec.get("forbidden_specialists") or []
    mentions = spec.get("must_mention") or []

    missing = [s for s in expected if s not in called]
    extra = [s for s in forbidden if s in called]
    unmentioned = [m for m in mentions if m.lower() not in response]

    checks = [
        1.0 - len(missing) / len(expected) if expected else 1.0,
        0.0 if extra else 1.0,
        1.0 - len(unmentioned) / len(mentions) if mentions else 1.0,
    ]
    notes = [f"called={sorted(called) or 'none'}"]
    if missing:
        notes.append(f"missing specialists={missing}")
    if extra:
        notes.append(f"should not call={extra}")
    if unmentioned:
        notes.append(f"response lacks={unmentioned}")
    return {"score": round(sum(checks) / len(checks), 4), "explanation": "; ".join(notes)}
