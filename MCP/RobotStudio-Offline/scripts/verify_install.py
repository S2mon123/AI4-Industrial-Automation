"""Descriptor/ownership/rollback tests in a temporary Chinese-path filesystem fixture."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from verify_package import ROOT, release_files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robotstudio-root", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="RS03-中文-") as folder:
        temp = Path(folder)
        module = temp / "模块"
        for path in release_files():
            dest = module / path.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
        installation = temp / "原厂版本元数据"
        (installation / "Bin/Addins/OtherPlugin").mkdir(parents=True)
        sentinel = installation / "Bin/Addins/OtherPlugin/keep.txt"
        sentinel.write_text("preserve", encoding="ascii")
        shutil.copyfile(
            args.robotstudio_root / "Bin/RobotStudio.exe", installation / "Bin/RobotStudio.exe"
        )
        private = temp / "private"
        # A private settings fixture avoids creation of drive-root runtime paths by this test.
        (module / "local-settings.json").write_text(
            json.dumps(
                {
                    "token": "x" * 44,
                    "workspace": str(private / "workspace"),
                    "runtime_workspace": str(private / "runtime"),
                    "port": 47745,
                    "robotstudio_root": str(installation),
                }
            ),
            encoding="utf-8",
        )

        def run(script):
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
                ],
                capture_output=True,
                timeout=30,
            )

        # Runtime fixtures require ASCII even while the module directory is Chinese.
        settings = json.loads((module / "local-settings.json").read_text())
        settings["runtime_workspace"] = str(
            temp.parent / ("RS03-runtime-" + temp.name.encode().hex()[-12:])
        )
        runtime = Path(settings["runtime_workspace"])
        (module / "local-settings.json").write_text(json.dumps(settings), encoding="utf-8")
        try:
            first = run("install.ps1")
            second = run("install.ps1")
            assert first.returncode == second.returncode == 0, (first.stderr, second.stderr)
            owner = installation / "Bin/Addins/EngiAxis.OfflineBootstrap03.path"
            owner.write_text(str(temp / "different-module"), encoding="utf-8-sig")
            before = (module / "local-settings.json").read_bytes()
            rejected = run("install.ps1")
            assert (
                rejected.returncode != 0 and before == (module / "local-settings.json").read_bytes()
            )
            owner.write_text(str(module), encoding="utf-8-sig")
            removed = run("uninstall.ps1")
            assert removed.returncode == 0 and sentinel.read_text() == "preserve"
            assert not owner.exists()
            print(
                json.dumps(
                    {
                        "status": "PASS",
                        "scope": "descriptor_fixture_only",
                        "native_load_proven": False,
                        "checks": [
                            "repeat_install",
                            "conflict_before_config_write",
                            "owned_uninstall",
                            "other_plugin_preserved",
                            "chinese_module_path",
                        ],
                    }
                )
            )
        finally:
            if runtime.exists():
                # This exact temporary directory is created by this test and contains no user files.
                if runtime.parent == temp.parent and runtime.name.startswith("RS03-runtime-"):
                    shutil.rmtree(runtime)


if __name__ == "__main__":
    main()
