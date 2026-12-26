"""Unit tests use fake native objects and provide no simulation evidence."""

from types import SimpleNamespace

import pytest

from powerfactory_bridge.adapters.pf2024 import PF2024Adapter, native_value
from powerfactory_bridge.config import Config
from powerfactory_bridge.errors import BridgeError


@pytest.mark.parametrize(
    "tool,arguments",
    [
        ("pf_export_diagram", {"diagram_path": "x", "confirm": True}),
        ("pf_create_demo", {"name": "Test", "confirm": True}),
        (
            "pf_import_project",
            {"file_path": "not-opened.pfd", "folder_name": "Test", "confirm": True},
        ),
        ("pf_prepare_load_flow", {"confirm": True}),
        ("pf_copy_project", {"source_project": "x", "name": "Test", "confirm": True}),
        (
            "pf_create_object",
            {"parent_path": "x", "class_name": "ElmTerm", "name": "Test", "confirm": True},
        ),
        ("pf_set_attributes", {"object_path": "x", "attributes": {"plini": 1.0}, "confirm": True}),
        ("pf_save_project", {"confirm": True}),
        ("pf_bess_case", {"name": "Test", "active_power_mw": 0.1, "confirm": True}),
        ("pf_create_diagram", {"name": "Test", "confirm": True}),
        ("pf_native_report", {"run_id": "x", "confirm": True}),
    ],
)
def test_default_read_only_prevents_creation_before_native_calls(tool, arguments):
    adapter = PF2024Adapter(object(), "24.0.2", Config())
    with pytest.raises(BridgeError) as error:
        adapter.dispatch(tool, arguments)
    assert error.value.code == "WRITE_DENIED"


def test_import_rejects_other_formats_before_copy_or_native_calls(tmp_path):
    from powerfactory_bridge.workspace import initialize

    workspace = tmp_path / "sandbox"
    initialize(str(workspace))
    source = tmp_path / "source.txt"
    source.write_text("original", encoding="utf-8")
    app = SimpleNamespace(GetWorkspaceDirectory=lambda: str(workspace))
    adapter = PF2024Adapter(app, "24.0.2", Config(workspace=str(workspace), allow_write=True))
    with pytest.raises(BridgeError) as error:
        adapter.import_project(str(source), "Denied", True)
    assert error.value.code == "IMPORT_FORMAT_DENIED"
    assert source.read_text(encoding="utf-8") == "original"
    assert sorted(p.name for p in workspace.iterdir()) == [".pfbridge-workspace.json"]


def test_input_batch_is_validated_before_any_attribute_is_set():
    state = {"plini": 1.0}
    writes = []
    obj = SimpleNamespace(
        HasAttribute=lambda a: a in state,
        GetAttribute=lambda a: state[a],
        SetAttribute=lambda a, v: writes.append((a, v)),
    )
    adapter = PF2024Adapter(object(), "24.0.2", Config())
    with pytest.raises(BridgeError):
        adapter._set(obj, {"plini": 2.0, "m:u": 1.0})
    assert writes == []


def test_attribute_failure_restores_previously_applied_values():
    state = {"plini": 1.0, "qlini": 0.2}

    def set_attribute(attribute, value):
        if attribute == "qlini" and value == 99:
            raise ValueError("Native rejected input")
        state[attribute] = value

    obj = SimpleNamespace(
        HasAttribute=lambda a: a in state,
        GetAttribute=lambda a: state[a],
        SetAttribute=set_attribute,
    )
    adapter = PF2024Adapter(object(), "24.0.2", Config())
    with pytest.raises(BridgeError) as error:
        adapter._set(obj, {"plini": 2.0, "qlini": 99})
    assert error.value.details["restoration_failed"] == []
    assert state == {"plini": 1.0, "qlini": 0.2}


def test_stale_results_and_non_finite_values_are_never_returned():
    adapter = PF2024Adapter(object(), "24.0.2", Config())
    with pytest.raises(BridgeError) as error:
        adapter.read_results("old")
    assert error.value.code == "STALE_RESULTS"
    with pytest.raises(BridgeError):
        native_value(float("nan"))
