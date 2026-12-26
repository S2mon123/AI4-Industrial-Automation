import json

import pytest

from powerfactory_bridge.config import Config
from powerfactory_bridge.errors import BridgeError
from powerfactory_bridge.workspace import initialize, validate


def test_workspace_marker_binds_to_real_directory(tmp_path):
    directory = tmp_path / "中文 工作区"
    record = initialize(str(directory))
    assert validate(str(directory))[1] == record
    with pytest.raises(BridgeError, match="empty"):
        initialize(str(directory))
    moved = tmp_path / "moved"
    directory.rename(moved)
    with pytest.raises(BridgeError):
        validate(str(moved))


def test_relative_configuration_paths_are_file_relative(tmp_path):
    file = tmp_path / "config.json"
    file.write_text(
        json.dumps({"artifact_root": "evidence", "workspace": "sandbox", "allow_write": True}),
        encoding="utf-8",
    )
    config = Config.load(str(file))
    assert config.artifact_root == str(tmp_path / "evidence")
    assert config.workspace == str(tmp_path / "sandbox")


@pytest.mark.parametrize(
    "arguments",
    [
        {"allow_write": "false"},
        {"allow_write": True},
        {"timeout_seconds": float("inf")},
        {"timeout_seconds": 0},
        {"python_executable": ""},
    ],
)
def test_config_rejects_unsafe_or_invalid_values(arguments):
    with pytest.raises(BridgeError):
        Config(**arguments)
