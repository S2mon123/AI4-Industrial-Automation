"""Load the vendor module only inside the owned worker or an embedded script."""

import configparser
import importlib
import os
import struct
import subprocess
import sys
import uuid
from pathlib import Path

from .config import Config
from .errors import BridgeError, native_error
from .workspace import validate


class NativeSession:
    def __init__(self, config: Config):
        self.config = config
        self.dll_directory = None
        self.app = None
        self.adapter = None
        self.lock_stream = None

    def connect(self):
        if sys.platform != "win32":
            raise BridgeError(
                "PLATFORM_UNSUPPORTED", "The PowerFactory 2024 adapter requires Windows x64"
            )
        root = Path(self.config.install_dir).resolve()
        module_path = root / "Python" / f"{sys.version_info.major}.{sys.version_info.minor}"
        self.dll_directory = os.add_dll_directory(str(root))
        sys.path.insert(0, str(module_path))
        try:
            module = importlib.import_module("powerfactory")
        except (ImportError, OSError) as exc:
            raise BridgeError(
                "NATIVE_IMPORT_ERROR", str(exc), details={"module_path": str(module_path)}
            ) from exc
        version = str(module.__version__)
        if not version.startswith("24.0."):
            raise BridgeError(
                "VERSION_UNSUPPORTED",
                "Only the 24.0 adapter has been implemented",
                details={"native_version": version},
            )
        args = [
            "/database.driver",
            "sqlite",
            "/lang",
            "en",
            "/instance",
            "PFBridge_" + uuid.uuid4().hex[:12],
        ]
        runtime_dir = os.environ.get("PFBRIDGE_RUNTIME_DIR")
        if not runtime_dir:
            raise BridgeError(
                "SESSION_CONFIG_MISSING", "Start this native session through the controller"
            )
        # Preserve only the configured vendor licence locator. All settings are session-local.
        original = configparser.ConfigParser(interpolation=None)
        original.read(root / "PowerFactory.ini", encoding="utf-8-sig")
        session_ini = configparser.ConfigParser(interpolation=None)
        session_ini["general"] = {"language": "en", "tempdirectory": runtime_dir}
        session_ini["advanced"] = {"engine": "true"}
        session_ini["license"] = {
            key: original.get("license", key, fallback="") for key in ["container", "server"]
        }
        session_ini["license"]["showLicenceManagerOnError"] = "false"
        ini_path = Path(runtime_dir) / "session.ini"
        with ini_path.open("w", encoding="utf-8") as stream:
            session_ini.write(stream)
        args.extend(["/ini", str(ini_path)])
        if self.config.workspace:
            workspace, _ = validate(self.config.workspace)
            args.extend(["/general.workspacedirectory", str(workspace)])
            if self.config.allow_write:
                self._lock(workspace)
        if not self.config.allow_write:
            args.append("/readonlymode")
        try:
            self.app = module.GetApplicationExt(
                self.config.username, None, subprocess.list2cmdline(args)
            )
        except Exception as exc:
            raise native_error(exc) from exc
        if self.app is None:
            raise BridgeError("CONNECTION_FAILED", "The native API returned no application")
        if self.config.workspace:
            actual = Path(self.app.GetWorkspaceDirectory()).resolve()
            if actual != Path(self.config.workspace).resolve():
                raise BridgeError(
                    "WORKSPACE_MISMATCH", "Native workspace does not match configuration"
                )
        from .adapters.pf2024 import PF2024Adapter

        self.adapter = PF2024Adapter(self.app, version, self.config)
        sdk_file = Path(module.__file__).resolve()
        self.adapter.runtime_info = {
            "bridge_native_loader_file": str(Path(__file__).resolve()),
            "sdk_module_file": str(sdk_file),
            "sdk_module_sha256": os.environ.get("PFBRIDGE_SDK_SHA256"),
            "sdk_hash_source": "controller-before-native-session",
            "native_python_executable": sys.executable,
            "native_python_version": list(sys.version_info[:3]),
            "native_python_bits": struct.calcsize("P") * 8,
            "api_mode": "external-GetApplicationExt-owned-process",
        }
        return self.adapter.context()

    def _lock(self, workspace):
        self.lock_stream = (workspace / ".pfbridge.lock").open("a+b")
        self.lock_stream.write(b"\0")
        self.lock_stream.flush()
        self.lock_stream.seek(0)
        try:
            import msvcrt

            msvcrt.locking(self.lock_stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            self.lock_stream.close()
            self.lock_stream = None
            raise BridgeError(
                "WORKSPACE_BUSY", "Another bridge owns this writable workspace"
            ) from exc

    def close(self):
        self.adapter = None
        self.app = None
        if self.lock_stream is not None:
            self.lock_stream.close()
            self.lock_stream = None
        if self.dll_directory is not None:
            self.dll_directory.close()
            self.dll_directory = None
