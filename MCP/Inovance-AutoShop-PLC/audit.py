"""Run an offline review from a workspace job description."""

import json
import sys

from src import core
from src.service import Job, autoshop_generate_report


def main():
    if len(sys.argv) != 2:
        print("Usage: python audit.py job.json", file=sys.stderr)
        return 2
    try:
        job = Job.model_validate_json(core.read(sys.argv[1], [".json"]))
        result = autoshop_generate_report(job)
    except (ValueError, OSError):
        result = dict(status="ERROR", code="INVALID_JOB")
    print(json.dumps(result, ensure_ascii=True))
    return {"PASS": 0, "FAIL": 1}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
