import sys

from powerfactory_bridge.discovery import inspect_python


def test_current_interpreter_is_inspected_without_starting_a_process(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("Current interpreter inspection should be in-process")

    monkeypatch.setattr("powerfactory_bridge.discovery.subprocess.run", unexpected)
    result = inspect_python(sys.executable)
    assert result["version"] == list(sys.version_info[:3])
    assert result["bits"] in [32, 64]
