"""ads_response_quality (1-5): is the answer direct, complete, and actionable for an operator?

Rubric: COMBINED_RUBRIC in ads_judge_lib.py (one shared judge call per case).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "tests", "eval"))

import ads_judge_lib as lib


def evaluate(instance):
    return lib.metric_from_judgment(instance, "response_quality")
