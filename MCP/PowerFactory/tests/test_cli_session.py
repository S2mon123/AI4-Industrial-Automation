import io
import json
import os
import subprocess
import sys
from pathlib import Path


def test_real_cli_entrypoint_streams_structured_errors_and_remains_available(tmp_path):
    entry = Path(__file__).resolve().parents[1] / "cli.py"
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"artifact_root": str(tmp_path / "runs")}), encoding="utf-8")
    requests = [
        {"id": "first", "tool": "pf_list_projects"},
        {"id": "bad", "tool": "pf_context", "arguments": {"unknown": True}},
        {"id": "end", "tool": "pf_disconnect"},
    ]
    result = subprocess.run(
        [sys.executable, str(entry), "--config", str(config), "session"],
        input="\n".join(json.dumps(r) for r in requests) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    responses = [json.loads(line) for line in result.stdout.splitlines()]
    assert [r["id"] for r in responses] == ["first", "bad", "end"]
    assert responses[0]["error"]["code"] == "NOT_CONNECTED"
    assert responses[1]["error"]["code"] == "INVALID_ARGUMENT"
    assert responses[2]["ok"]


def test_malformed_session_request_does_not_trigger_a_native_call():
    from powerfactory_bridge.cli import run_session

    class Unexpected:
        def call(self, *args):
            raise AssertionError("Malformed input must not reach the controller")

    source = io.StringIO('[]\n{"id": [], "tool": "pf_context"}\nnot-json\n')
    output = io.StringIO()
    assert run_session(Unexpected(), source, output) == 0
    responses = [json.loads(line) for line in output.getvalue().splitlines()]
    assert all(not r["ok"] and r["error"]["code"] == "INVALID_REQUEST" for r in responses)
