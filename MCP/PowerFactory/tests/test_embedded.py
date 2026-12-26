import json
from types import SimpleNamespace

from powerfactory_bridge.embedded import run_job


def test_embedded_jobs_do_not_start_an_application_or_execute_write_tools(tmp_path, monkeypatch):
    module = SimpleNamespace(__version__="24.0.2")
    monkeypatch.setitem(__import__("sys").modules, "powerfactory", module)
    request = tmp_path / "job.json"
    request.write_text(
        json.dumps([{"tool": "pf_create_demo", "arguments": {"name": "Denied", "confirm": True}}]),
        encoding="utf-8",
    )
    results = run_job(request, tmp_path / "result.json", app=object())
    assert results[0]["error"]["code"] == "EMBEDDED_TOOL_DENIED"
    assert (
        json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))["mode"]
        == "embedded-read-tools"
    )
