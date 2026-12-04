"""Re-run eval cases whose generation failed (429s, MALFORMED_RESPONSE) and merge them back.

`agents-cli eval generate` drops a case that errors (or leaves it without an
agent response), so it is never graded. This helper finds those cases, re-runs
only them (same ADS_STATE_DIR, so backend state continues from the main run),
and replaces them in the trace file.

Usage:
    python scripts/retry_failed_traces.py <dataset.json> <traces_file> [--attempts 3]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def _response_text(case: dict) -> str:
    texts = []
    for cand in case.get("responses") or []:
        resp = (cand or {}).get("response") or {}
        texts += [p.get("text", "") for p in resp.get("parts") or [] if isinstance(p, dict)]
    return "".join(texts).strip()


def failed_case_ids(traces: dict, expected_ids: list[str] | None = None) -> list[str]:
    present = {c.get("eval_case_id"): c for c in traces["eval_cases"]}
    ids = expected_ids or list(present)
    return [i for i in ids if i not in present or not _response_text(present[i]) or present[i].get("error")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset")
    parser.add_argument("traces")
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args()

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    by_id = {c["eval_case_id"]: c for c in dataset["eval_cases"]}
    order = list(by_id)
    traces_path = Path(args.traces)

    for attempt in range(1, args.attempts + 1):
        traces = json.loads(traces_path.read_text(encoding="utf-8"))
        failed = failed_case_ids(traces, order)
        if not failed:
            print("[retry] all cases have agent responses")
            return 0
        print(f"[retry] attempt {attempt}/{args.attempts}: re-running {failed}")
        time.sleep(20 * attempt)  # let per-minute quota recover

        with tempfile.TemporaryDirectory() as tmp:
            subset = Path(tmp) / "retry-dataset.json"
            out = Path(tmp) / "retry-traces.json"
            subset.write_text(json.dumps({"eval_cases": [by_id[i] for i in failed]}), encoding="utf-8")
            proc = subprocess.run(
                ["agents-cli", "eval", "generate", "--dataset", str(subset), "--output", str(out), "--concurrency", "1"],
                check=False,
            )
            if proc.returncode != 0 or not out.exists():
                continue
            retried = {c["eval_case_id"]: c for c in json.loads(out.read_text(encoding="utf-8"))["eval_cases"]}

        current = {c["eval_case_id"]: c for c in traces["eval_cases"]}
        for cid, case in retried.items():
            if _response_text(case):
                current[cid] = case
        traces["eval_cases"] = [current[i] for i in order if i in current]
        traces_path.write_text(json.dumps(traces, indent=2), encoding="utf-8")

    still = failed_case_ids(json.loads(traces_path.read_text(encoding="utf-8")), order)
    print(f"[retry] still failing after {args.attempts} attempts: {still}" if still else "[retry] all cases recovered")
    return 1 if still else 0


if __name__ == "__main__":
    sys.exit(main())
