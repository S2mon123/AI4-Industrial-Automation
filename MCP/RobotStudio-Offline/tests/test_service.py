import json
from pathlib import Path
from unittest.mock import patch

import pytest

from engiaxis_rs import planning
from engiaxis_rs.service import ROOT, dispatch
from engiaxis_rs.stdio import response


def test_invalid_frame_and_extra_arguments_never_connect():
    with patch("socket.create_connection") as connect:
        for op, args in [("unknown", {}), ("rs_station_create", {"host": "192.168.0.1"})]:
            assert dispatch(op, args)["error"]["code"] == "INVALID_ARGUMENT"
        plan = planning.text_plan()
        value = dispatch(
            "rs_path_create",
            {
                "name": "p",
                "tool": "t",
                "workobject": "w",
                "points": plan["points"],
                "quaternion_wxyz": [0, 0, 0, 0],
            },
        )
        assert value["error"]["code"] in {"INVALID_ARGUMENT", "LOCAL_FILE_MISSING"}
        connect.assert_not_called()


def test_malformed_request_preserves_jsonrpc_id():
    value = response({"jsonrpc": "2.0", "id": 23, "method": "tools/call", "params": {}})
    assert value["id"] == 23 and value["error"]["code"] == -32602
    value = response({"jsonrpc": "2.0", "id": 24, "method": "initialize", "params": None})
    assert value["id"] == 24 and value["error"]["code"] == -32602


def test_protocol_negotiation():
    for protocol in ("2024-11-05", "2025-03-26", "2025-06-18"):
        value = response(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": protocol},
            }
        )
        assert value["result"]["protocolVersion"] == protocol


def test_editable_plan_lifts_and_input_boundaries():
    plan = planning.text_plan()
    for before, after in zip(plan["points"], plan["points"][1:]):
        if after["pen_down"]:
            assert before["xyz_mm"][2] == after["xyz_mm"][2] == 0
    for kwargs in ({"height_mm": float("nan")}, {"text": "unsupported"}, {"lift_mm": -1}):
        with pytest.raises(ValueError):
            planning.text_plan(**kwargs)


def test_workspace_escape(tmp_path: Path):
    with pytest.raises(ValueError):
        planning.inside(tmp_path, "../outside")
    assert planning.inside(tmp_path, "中文/file.json").parent.name == "中文"


def test_flat_manifest_contract():
    from engiaxis_rs.assets import verify

    verify(ROOT)
    spec = json.loads((ROOT / "bridge.json").read_text())
    assert all("/" not in name and "\\" not in name for name in spec["sha256"])
    assert b"\r\n" not in (ROOT / "tools.json").read_bytes()
