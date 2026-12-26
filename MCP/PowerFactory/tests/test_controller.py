import io
import queue

from powerfactory_bridge.config import Config
from powerfactory_bridge.controller import Controller


class DeadProcess:
    def __init__(self):
        self.stopped = False
        self.stdin = io.StringIO()
        self.stdout = None
        self.stderr = None

    def poll(self):
        return None if not self.stopped else 1

    def terminate(self):
        self.stopped = True

    def wait(self, timeout):
        return 1


def test_timeout_stops_owned_worker_and_never_replays(tmp_path):
    client = Controller(Config(timeout_seconds=1, artifact_root=str(tmp_path)))
    process = DeadProcess()
    client.process = process
    client.responses = queue.Queue()
    response = client.call("pf_context")
    assert not response["ok"]
    assert response["error"]["code"] == "TIMEOUT"
    assert response["error"]["details"]["outcome_unknown"]
    assert process.stopped
    assert client.call("pf_context")["error"]["code"] == "NOT_CONNECTED"


def test_protocol_identifier_mismatch_discards_worker(tmp_path):
    client = Controller(Config(artifact_root=str(tmp_path)))
    process = DeadProcess()
    client.process = process
    client.responses.put({"id": 900, "ok": True, "result": {}})
    response = client.call("pf_context")
    assert response["error"]["code"] == "PROTOCOL_ERROR"
    assert process.stopped


def test_controller_rejects_unknown_tool_without_native_process(tmp_path):
    client = Controller(Config(artifact_root=str(tmp_path)))
    assert client.call("arbitrary_execute")["error"]["code"] == "UNKNOWN_TOOL"
    assert client.process is None


def test_failed_worker_launch_returns_a_structured_error_and_removes_session_files(
    tmp_path, monkeypatch
):
    import sys

    module = tmp_path / "Python" / f"{sys.version_info.major}.{sys.version_info.minor}"
    module.mkdir(parents=True)
    (module / "powerfactory.pyd").touch()
    monkeypatch.setattr("powerfactory_bridge.controller.select_installation", lambda _: tmp_path)

    def denied(*args, **kwargs):
        raise OSError("Worker launch denied")

    monkeypatch.setattr("powerfactory_bridge.controller.subprocess.Popen", denied)
    client = Controller(Config(artifact_root=str(tmp_path / "artifacts")))
    response = client.call("pf_connect")
    assert response["error"]["code"] == "WORKER_START_FAILED"
    assert client.runtime_directory is None
    assert client.process is None
