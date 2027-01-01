import json
from unittest.mock import patch

from engiaxis_rs.service import ROOT, dispatch


def local_settings(tmp_path):
    return {
        "port": 47745,
        "allow_offline_writes": True,
        "token": "x" * 44,
        "workspace": str(tmp_path / "work"),
        "runtime_workspace": str(tmp_path / "runtime"),
        "robotstudio_root": str(tmp_path),
    }


def test_connect_failure_has_request_id_and_no_retry(tmp_path):
    with (
        patch("engiaxis_rs.service.settings", return_value=local_settings(tmp_path)),
        patch("socket.create_connection", side_effect=ConnectionRefusedError("fixture")) as connect,
    ):
        value = dispatch("rs_health", {}, "request_123")
    assert value["request_id"] == "request_123"
    assert value["error"]["code"] == "BRIDGE_UNAVAILABLE"
    connect.assert_called_once()


def test_bad_path_does_not_create_output(tmp_path):
    with patch("engiaxis_rs.service.settings", return_value=local_settings(tmp_path)):
        value = dispatch("rs_controller_create", {"directory": "../escape", "name": "Safe"})
    assert value["error"]["code"] == "INVALID_ARGUMENT"
    assert not (tmp_path / "escape").exists()


def test_claims_do_not_inherit_global_pass(tmp_path):
    import shutil
    import subprocess
    import sys

    (tmp_path / "scripts").mkdir()
    (tmp_path / "references").mkdir()
    shutil.copyfile(ROOT / "scripts/claims.py", tmp_path / "scripts/claims.py")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion="0.3.0"\n', encoding="utf-8")
    (tmp_path / "tools.json").write_text('[{"name":"rs_simulation_start"}]', encoding="utf-8")
    proof = {
        "version": "0.2.0",
        "status": "PASS",
        "tools": {"rs_simulation_start": {"native_test": "PASS"}},
    }
    (tmp_path / "references/verification.json").write_text(json.dumps(proof), encoding="utf-8")
    subprocess.run([sys.executable, str(tmp_path / "scripts/claims.py")], check=True)
    result = json.loads((tmp_path / "capabilities.json").read_text(encoding="utf-8"))
    assert result["tools"][0]["native_test"] == "NOT RUN"
