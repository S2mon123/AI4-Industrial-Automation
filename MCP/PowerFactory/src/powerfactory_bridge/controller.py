"""Serialize native operations in a disposable worker with bounded waits."""

import hashlib
import json
import os
import queue
import subprocess
import tempfile
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from . import __version__
from .config import Config
from .contracts import validate_call
from .discovery import inspect_python, installations, select_installation
from .errors import BridgeError


class Controller:
    def __init__(self, config: Config):
        self.config = config
        self.process = None
        self.responses = queue.Queue()
        self.messages = deque(maxlen=30)
        self.lock = threading.RLock()
        self.sequence = 0
        self.audit_id = uuid.uuid4().hex
        self.runtime_directory = None

    def health(self):
        runtime = inspect_python(self.config.python_executable)
        found = installations(self.config.install_dir)
        matched = [
            p
            for p in found
            if f"{runtime['version'][0]}.{runtime['version'][1]}" in p["python_modules"]
            and runtime["bits"] == p["bits"]
        ]
        return {
            "bridge_version": __version__,
            "installations": found,
            "python": runtime,
            "matching_installations": len(matched),
            "native_connection_tested": False,
            "license_status": "NOT_RUN",
            "mode": "sandbox-write" if self.config.allow_write else "read-only",
            "version_policy": "24.0 adapter only. Other releases require a separately tested adapter.",
            "connected": self.process is not None and self.process.poll() is None,
        }

    def _start(self):
        root = select_installation(self.config.install_dir)
        runtime = inspect_python(self.config.python_executable)
        module = root / "Python" / ".".join(map(str, runtime["version"][:2])) / "powerfactory.pyd"
        if runtime["bits"] != 64 or not module.is_file():
            raise BridgeError(
                "PYTHON_ABI_MISMATCH",
                "Select a 64-bit Python interpreter matching a bundled native module",
                details={"python": runtime, "installation": str(root)},
            )
        config = self.config.as_dict()
        config["install_dir"] = str(root)
        self.responses = queue.Queue()
        self.messages.clear()
        env = os.environ.copy()
        try:
            env["PFBRIDGE_SDK_SHA256"] = hashlib.sha256(module.read_bytes()).hexdigest()
        except OSError as exc:
            raise BridgeError(
                "SDK_FILE_UNREADABLE", "The selected original module cannot be read"
            ) from exc
        env.update(
            {
                "PYTHONIOENCODING": "utf-8",
                "PYTHONUTF8": "1",
                "PYTHONPATH": str(Path(__file__).resolve().parent.parent),
            }
        )
        temporary_parent = None
        if self.config.temporary_root:
            temporary_parent = Path(self.config.temporary_root).expanduser().resolve()
            try:
                temporary_parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise BridgeError("TEMPORARY_DIRECTORY_UNAVAILABLE", str(exc)) from exc
        self.runtime_directory = tempfile.TemporaryDirectory(
            prefix="pfbridge-session-", dir=temporary_parent
        )
        env["PFBRIDGE_RUNTIME_DIR"] = self.runtime_directory.name
        env["TEMP"] = self.runtime_directory.name
        env["TMP"] = self.runtime_directory.name
        try:
            process = subprocess.Popen(
                [self.config.python_executable, "-u", "-m", "powerfactory_bridge.worker"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            self.runtime_directory.cleanup()
            self.runtime_directory = None
            raise BridgeError("WORKER_START_FAILED", str(exc)) from exc
        self.process = process
        responses = self.responses
        messages = self.messages

        def read_responses():
            try:
                for line in process.stdout:
                    try:
                        responses.put(json.loads(line))
                    except ValueError:
                        messages.append("Malformed native worker response")
            except (OSError, ValueError):
                pass
            finally:
                responses.put(None)

        def read_messages():
            try:
                for line in process.stderr:
                    messages.append(line.rstrip()[:1000])
            except (OSError, ValueError):
                pass

        threading.Thread(target=read_responses, daemon=True).start()
        threading.Thread(target=read_messages, daemon=True).start()
        try:
            return self._request("__connect__", config)
        except BridgeError:
            self.close(force=True)
            raise

    def _request(self, name, arguments):
        self.sequence += 1
        request_id = self.sequence
        try:
            self.process.stdin.write(
                json.dumps(
                    {"id": request_id, "name": name, "arguments": arguments},
                    ensure_ascii=False,
                    allow_nan=False,
                )
                + "\n"
            )
            self.process.stdin.flush()
            response = self.responses.get(timeout=self.config.timeout_seconds)
        except queue.Empty as exc:
            self.close(force=True)
            raise BridgeError(
                "TIMEOUT",
                "Native operation exceeded its deadline. The owned worker was stopped. Reconnect explicitly and read back before retrying a write.",
                details={"operation": name, "outcome_unknown": True},
            ) from exc
        except (OSError, ValueError) as exc:
            self.close(force=True)
            raise BridgeError(
                "WORKER_DISCONNECTED",
                "Native worker connection was lost. Reconnect explicitly.",
                details={"operation": name, "outcome_unknown": True},
            ) from exc
        if response is None:
            diagnostic = list(self.messages)
            process = self.process
            self.close(force=True)
            raise BridgeError(
                "WORKER_EXITED",
                "Native worker exited. No operation was replayed.",
                details={
                    "operation": name,
                    "diagnostic_tail": diagnostic,
                    "native_exit_code": process.poll() if process else None,
                    "outcome_unknown": True,
                },
            )
        if response.get("id") != request_id:
            self.close(force=True)
            raise BridgeError("PROTOCOL_ERROR", "Native worker response identifier did not match")
        if not response.get("ok"):
            error = response["error"]
            raise BridgeError(
                error["code"],
                error["message"],
                retryable=error.get("retryable", False),
                details=error.get("details"),
            )
        return response["result"]

    def call(self, name, arguments=None):
        arguments = {} if arguments is None else arguments
        started = time.monotonic()
        with self.lock:
            try:
                validate_call(name, arguments)
                if name == "pf_health":
                    result = self.health()
                elif name == "pf_disconnect":
                    self.close()
                    result = {"connected": False}
                elif name == "pf_connect":
                    if self.process is not None and self.process.poll() is None:
                        result = self._request("pf_context", {})
                    else:
                        self.close(force=True)
                        result = self._start()
                else:
                    if self.process is None or self.process.poll() is not None:
                        raise BridgeError("NOT_CONNECTED", "Call pf_connect first")
                    result = self._request(name, arguments)
                envelope = {"ok": True, "result": result}
            except BridgeError as exc:
                envelope = {"ok": False, "error": exc.as_dict()}
            envelope["meta"] = {
                "operation": name,
                "bridge_version": __version__,
                "duration_ms": round((time.monotonic() - started) * 1000),
                "evidence": "environment"
                if name == "pf_health"
                else "native-api"
                if envelope["ok"]
                else "bridge-error",
            }
            self._audit(envelope)
            return envelope

    def _audit(self, envelope):
        try:
            root = Path(self.config.artifact_root).expanduser().resolve()
            root.mkdir(parents=True, exist_ok=True)
            entry = {
                "operation": envelope["meta"]["operation"],
                "ok": envelope["ok"],
                "duration_ms": envelope["meta"]["duration_ms"],
            }
            if not entry["ok"]:
                entry["error_code"] = envelope["error"]["code"]
            with (root / f"audit-{self.audit_id}.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry) + "\n")
        except OSError:
            envelope["meta"]["audit_warning"] = "Audit file could not be written"

    def close(self, force=False):
        with self.lock:
            process, self.process = self.process, None
            if process is None:
                if self.runtime_directory is not None:
                    self.runtime_directory.cleanup()
                    self.runtime_directory = None
                return
            if process.poll() is None:
                if not force:
                    try:
                        process.stdin.close()
                        process.wait(timeout=5)
                    except (OSError, subprocess.TimeoutExpired):
                        force = True
                if force and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
            for stream in [process.stdin, process.stdout, process.stderr]:
                if stream is not None and not stream.closed:
                    stream.close()
            if self.runtime_directory is not None:
                self.runtime_directory.cleanup()
                self.runtime_directory = None
