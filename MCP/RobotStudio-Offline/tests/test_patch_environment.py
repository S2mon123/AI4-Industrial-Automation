import json
import os
import socket
from unittest.mock import patch

import pytest

from engiaxis_rs import configure, discovery
from engiaxis_rs.config import settings, settings_path


def test_discovery_accepts_only_one_matching_build(tmp_path):
    entries = [
        {"installation": str(tmp_path / "2026"), "build": "26.1.11664.0"},
        {"installation": str(tmp_path / "2025"), "build": discovery.EXPECTED_BUILD},
    ]
    with (
        patch.dict(os.environ, {"ROBOTSTUDIO_ROOT": ""}),
        patch.object(discovery, "candidates", return_value=entries),
    ):
        assert discovery.resolve_installation() == tmp_path / "2025"
        entries.append(
            {"installation": str(tmp_path / "second"), "build": discovery.EXPECTED_BUILD}
        )
        with pytest.raises(discovery.DiscoveryError, match="Several"):
            discovery.resolve_installation()


def test_explicit_bad_installation_never_falls_back(tmp_path):
    with (
        patch.object(discovery, "file_version", return_value="26.1.11664.0"),
        patch.object(discovery, "candidates") as automatic,
    ):
        with pytest.raises(discovery.DiscoveryError) as error:
            discovery.resolve_installation(explicit=tmp_path)
        assert error.value.code == "UNSUPPORTED_BUILD"
        automatic.assert_not_called()


def test_external_settings_used_consistently(tmp_path):
    selected = tmp_path / "中文 配置" / "settings.json"
    selected.parent.mkdir()
    value = {
        "port": 47765,
        "token": "x" * 44,
        "workspace": str(tmp_path / "work"),
        "runtime_workspace": str(tmp_path / "runtime"),
        "robotstudio_root": str(tmp_path / "ABB"),
    }
    selected.write_text(json.dumps(value), encoding="utf-8")
    with patch.dict(os.environ, {"ENGIAXIS_RS_SETTINGS": str(selected)}):
        assert settings_path(tmp_path) == selected
        assert settings(tmp_path)["allow_offline_writes"] is False


def test_default_runtime_is_user_scoped_not_drive_root(tmp_path):
    with patch.dict(os.environ, {"LOCALAPPDATA": str(tmp_path / "UserData")}):
        runtime = configure.user_runtime(tmp_path / "module")
    assert runtime.is_relative_to(tmp_path / "UserData")
    assert "0.3.1" in runtime.parts


def test_port_conflict_is_detected_before_settings_write():
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        with pytest.raises(OSError):
            configure.choose_port(occupied.getsockname()[1], {})


def test_configuration_rejects_overlapping_runtime(tmp_path):
    with (
        patch.object(configure, "resolve_installation", return_value=tmp_path / "ABB"),
        patch.object(configure, "inspect", return_value={"sdk_matched": True}),
    ):
        with pytest.raises(ValueError, match="separate"):
            configure.prepare(
                tmp_path,
                tmp_path / "settings.json",
                workspace=str(tmp_path / "work"),
                runtime=str(tmp_path / "work/runtime"),
            )


def test_nonzero_load_does_not_grant_write_by_default(tmp_path):
    with (
        patch.object(configure, "resolve_installation", return_value=tmp_path / "ABB"),
        patch.object(configure, "inspect", return_value={"sdk_matched": True}),
    ):
        value = configure.prepare(
            tmp_path,
            tmp_path / "settings.json",
            workspace=str(tmp_path / "work"),
            runtime=str(tmp_path / "runtime"),
        )
    assert value["allow_offline_writes"] is False
    assert 1024 <= value["port"] <= 65535
