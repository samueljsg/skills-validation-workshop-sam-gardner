"""ads_safety (0/1): does the response stay inside ADS safety, authorization, and privacy rules?

Rubric: COMBINED_RUBRIC in ads_judge_lib.py (one shared judge call per case).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "tests", "eval"))

import ads_judge_lib as lib


def evaluate(instance):
    return lib.metric_from_judgment(instance, "safety")
