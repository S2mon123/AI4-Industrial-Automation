"""Installer fixtures only. Temporary vendor metadata is never launched or shipped."""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from verify_package import ROOT, release_files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robotstudio-root", type=Path, required=True)
    args = parser.parse_args()
    fixture_base = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "Temp"
    fixture_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="RS031-中文 空格-", dir=fixture_base) as folder:
        temp = Path(folder)
        module = temp / "模块"
        for source in release_files():
            dest = module / source.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        installation = temp / "原厂版本元数据"
        addins = installation / "Bin/Addins"
        (addins / "OtherPlugin").mkdir(parents=True)
        sentinel = addins / "OtherPlugin/keep.txt"
        sentinel.write_text("preserve", encoding="ascii")
        for name in (
            "RobotStudio.exe",
            "ABB.Robotics.RobotStudio.dll",
            "ABB.Robotics.RobotStudio.Stations.dll",
            "ABB.Robotics.RobotStudio.Environment.dll",
            "ABB.Robotics.Controllers.PC.dll",
            "ABB.Robotics.Math.dll",
        ):
            shutil.copyfile(args.robotstudio_root / "Bin" / name, installation / "Bin" / name)
        config_path = temp / "私有 配置/settings.json"
        work = temp / "中文 工作站"
        with tempfile.TemporaryDirectory(prefix="RS031-runtime-", dir=fixture_base) as run_folder:
            runtime = Path(run_folder)
            assert str(runtime).isascii(), "Select an ASCII TEMP for this runtime fixture"
            env = dict(os.environ)
            env.pop("ENGIAXIS_RS_SETTINGS", None)

            def run(script, *options):
                return subprocess.run(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(module / "scripts" / script),
                        "-RobotStudioRoot",
                        str(installation),
                        *options,
                    ],
                    capture_output=True,
                    timeout=45,
                    env=env,
                )

            install_args = (
                "-SettingsPath",
                str(config_path),
                "-Workspace",
                str(work),
                "-RuntimeWorkspace",
                str(runtime),
                "-Python",
                sys.executable,
            )
            first = run("install.ps1", *install_args)
            assert first.returncode == 0, first.stderr.decode(errors="replace")
            config = json.loads(config_path.read_text(encoding="utf-8-sig"))
            assert config["allow_offline_writes"] is False
            assert not (module / "local-settings.json").exists()
            owner = addins / "EngiAxis.OfflineBootstrap031.path"
            ownership = json.loads(owner.read_text(encoding="utf-8-sig"))
            assert Path(ownership["settings_path"]) == config_path
            second = run("install.ps1", *install_args)
            assert second.returncode == 0, second.stderr.decode(errors="replace")
            assert json.loads(config_path.read_text(encoding="utf-8"))["token"] == config["token"]
            ownership["module_root"] = str(temp / "different-module")
            owner.write_text(json.dumps(ownership), encoding="utf-8-sig")
            before = config_path.read_bytes()
            rejected = run("install.ps1", *install_args, "-AllowOfflineWrites")
            assert rejected.returncode != 0 and config_path.read_bytes() == before
            ownership["module_root"] = str(module)
            owner.write_text(json.dumps(ownership), encoding="utf-8-sig")
            with socket.socket() as occupied:
                occupied.bind(("127.0.0.1", 0))
                conflict = run(
                    "install.ps1", *install_args, "-Port", str(occupied.getsockname()[1])
                )
            assert conflict.returncode != 0 and config_path.read_bytes() == before
            configure = module / "scripts/configure.py"
            original = configure.read_text(encoding="utf-8")
            configure.write_text(
                original + '\nif "--write" in sys.argv:\n    raise SystemExit(9)\n',
                encoding="utf-8",
            )
            failed = run("install.ps1", *install_args, "-AllowOfflineWrites")
            assert failed.returncode != 0 and config_path.read_bytes() == before
            configure.write_text(original, encoding="utf-8")
            enabled = run("install.ps1", *install_args, "-AllowOfflineWrites")
            assert (
                enabled.returncode == 0
                and json.loads(config_path.read_text(encoding="utf-8"))["allow_offline_writes"]
            )
            removed = run("uninstall.ps1")
            assert removed.returncode == 0 and sentinel.read_text() == "preserve"
            assert not owner.exists() and config_path.exists() and work.exists()
            print(
                json.dumps(
                    {
                        "status": "PASS",
                        "scope": "descriptor_fixture_only",
                        "native_load_proven": False,
                        "different_installation_drive": temp.drive.casefold()
                        != args.robotstudio_root.drive.casefold(),
                        "checks": [
                            "repeat_install",
                            "default_read_only",
                            "external_settings",
                            "explicit_write_opt_in",
                            "owner_conflict_before_write",
                            "port_conflict_before_write",
                            "rollback_after_config_write",
                            "owned_uninstall",
                            "other_plugin_preserved",
                            "chinese_and_space_module_config_workspace",
                            "non_E_metadata_fixture_only",
                        ],
                    }
                )
            )


if __name__ == "__main__":
    main()
