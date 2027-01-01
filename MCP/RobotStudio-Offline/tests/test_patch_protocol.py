import io
from unittest.mock import MagicMock, patch

import pytest

from engiaxis_rs import service


def configuration(tmp_path, allow=True):
    return {
        "port": 47765,
        "token": "x" * 44,
        "workspace": str(tmp_path / "work"),
        "runtime_workspace": str(tmp_path / "runtime"),
        "robotstudio_root": str(tmp_path / "ABB"),
        "allow_offline_writes": allow,
    }


@pytest.mark.parametrize(
    "payload", [b"{broken}\n", b'{"ok":true,"request_id":"wrong","operation":"rs_health"}\n']
)
def test_post_submission_bad_response_is_unknown_not_argument_error(tmp_path, payload):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    reader = MagicMock()
    reader.__enter__.return_value = io.BytesIO(payload)
    connection.makefile.return_value = reader
    with (
        patch.object(service, "settings", return_value=configuration(tmp_path)),
        patch.object(service.assets, "verify"),
        patch("socket.create_connection", return_value=connection) as connect,
    ):
        value = service.dispatch("rs_health", {}, "same_request")
    assert value["error"]["code"] == "OUTCOME_UNKNOWN"
    assert value["request_id"] == "same_request"
    connect.assert_called_once()
    connection.sendall.assert_called_once()


def test_default_read_mode_rejects_native_write_before_connect(tmp_path):
    with (
        patch.object(service, "settings", return_value=configuration(tmp_path, False)),
        patch("socket.create_connection") as connect,
    ):
        value = service.dispatch("rs_station_create", {})
    assert value["error"]["code"] == "ACCESS_DENIED"
    connect.assert_not_called()


def test_worker_receives_external_settings_path(tmp_path):
    worker = MagicMock()
    worker.communicate.return_value = ('{"ok":true,"result":[]}', "")
    worker.returncode = 0
    external = tmp_path / "selected.json"
    with (
        patch.object(service, "settings_path", return_value=external),
        patch.object(service.subprocess, "Popen", return_value=worker) as spawn,
    ):
        result = service.provision(tmp_path, configuration(tmp_path), "rs_controller_catalog", {})
    assert result["ok"]
    assert spawn.call_args.args[0][1] == str(external)
