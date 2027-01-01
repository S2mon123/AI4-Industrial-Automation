"""Explicitly exhaust the mutation budget during a local run and verify reserved stop."""

import concurrent.futures
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engiaxis_rs.config import settings  # noqa: E402
from engiaxis_rs.service import dispatch  # noqa: E402


def main() -> None:
    output = {"version": "0.3.1", "status": "NOT RUN", "checks": {}}
    output["native_asset_sha256"] = hashlib.sha256(
        (ROOT / "prebuilt/EngiAxis.RobotStudio031.dll").read_bytes()
    ).hexdigest()
    config = settings(ROOT)
    path = Path(config["workspace"]) / "budget-regression.json"

    def call(name, args=None):
        value = dispatch(name, args or {})
        if not value["ok"]:
            raise RuntimeError(value)
        return value["result"]

    try:
        call(
            "rs_path_validate",
            {
                "name": "WriteEngiAxis",
                "robot": "IRB6700",
                "obstacles": ["TableTop", "WritingBoard"],
            },
        )
        call("rs_rapid_sync", {"name": "WriteEngiAxis"})
        call("rs_simulation_start", {"name": "WriteEngiAxis", "robot": "IRB6700", "timeout_s": 120})
        remaining = call("rs_health")["mutation_budget_remaining"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(
                pool.map(
                    lambda _: dispatch("rs_trace_set", {"robot": "IRB6700", "enabled": False}),
                    range(remaining + 5),
                )
            )
        assert all(
            not reply["ok"] and reply["error"]["code"] in {"RUN_ACTIVE", "SESSION_LIMIT"}
            for reply in replies
        )
        assert call("rs_health")["mutation_budget_remaining"] == 0
        output["checks"]["mutation_limit_reached_while_running"] = "PASS"
        stopped = call("rs_simulation_stop")
        assert stopped["rapid_state"] == "Stopped" and stopped["state"] == "cancelled", stopped
        output["checks"]["reserved_stop_after_budget_exhaustion"] = "PASS"
        assert call("rs_simulation_status")["rapid_state"] == "Stopped"
        output["checks"]["reserved_status_after_budget_exhaustion"] = "PASS"
        output.update(status="PASS", rejected_mutations=len(replies))
    finally:
        path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output))


if __name__ == "__main__":
    main()
