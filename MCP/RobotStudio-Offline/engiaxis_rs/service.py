"""Public operations with explicit errors, bounded IPC and no automatic retries."""

import json
import re
import socket
import subprocess
import uuid
from pathlib import Path
from typing import Any

from . import assets, journal, planning
from .config import installation, settings, settings_path
from .contracts import check
from .discovery import DiscoveryError, resolve_installation
from .environment import inspect

ROOT = Path(__file__).resolve().parents[1]
RESPONSE_LIMIT = 4 * 1024 * 1024


class SubmittedOutcomeUnknown(RuntimeError):
    """A native operation was submitted but the authoritative outcome is missing."""


def failure(
    operation: str, request_id: str, code: str, message: str, **extra: Any
) -> dict[str, Any]:
    return {
        "ok": False,
        "operation": operation,
        "request_id": request_id,
        "error": {"code": code, "message": message, **extra},
    }


def provision(
    root: Path, config: dict[str, Any], operation: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    command = [str(root / "prebuilt/VcProvisioner.exe"), str(settings_path(root))]
    if operation == "rs_controller_catalog":
        command += ["catalog"]
    else:
        target = planning.inside(config["runtime_workspace"], arguments["directory"])
        if target.exists():
            raise FileExistsError("Controller output already exists")
        planning.identifier(arguments["name"])
        command += [
            "create",
            str(target),
            arguments["name"],
            arguments.get("robot_feature", "abb.robotics.robotware.robots.irb6700.235-2_65"),
        ]
    process = subprocess.Popen(
        command,
        cwd=config["robotstudio_root"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        stdout, _ = process.communicate(timeout=240)
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()
        raise SubmittedOutcomeUnknown(
            "Provisioning timed out; inspect partial output and private worker receipt before retry"
        ) from None
    if not stdout.strip():
        raise SubmittedOutcomeUnknown(
            "Native worker returned no structured response; inspect the output directory"
        )
    try:
        value = json.loads(stdout.strip().splitlines()[-1])
    except ValueError:
        raise SubmittedOutcomeUnknown(
            "Native worker returned malformed output; do not recreate the same system automatically"
        ) from None
    if not isinstance(value, dict) or not isinstance(value.get("ok"), bool):
        raise SubmittedOutcomeUnknown("Invalid native worker response")
    if process.returncode and value["ok"]:
        raise SubmittedOutcomeUnknown("Native worker exit code conflicts with its result")
    return value


def dispatch(
    operation: str,
    arguments: dict[str, Any],
    request_id: str | None = None,
    *,
    root: Path | None = None,
) -> dict[str, Any]:
    root = root or ROOT
    request_id = request_id or uuid.uuid4().hex
    sent = False
    receipt_workspace: str | None = None

    def finish(value: dict[str, Any]) -> dict[str, Any]:
        if receipt_workspace is not None:
            try:
                journal.complete(receipt_workspace, request_id, value)
            except (OSError, RuntimeError, ValueError):
                return failure(
                    operation,
                    request_id,
                    "OUTCOME_UNKNOWN",
                    "Mutation outcome could not be persisted; inspect the native request ID before retry",
                    retryable=False,
                )
        return value

    def finish_failure(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return finish(failure(*args, **kwargs))

    def reserve(config: dict[str, Any], route: str) -> dict[str, Any] | None:
        nonlocal receipt_workspace
        previous = journal.reserve(config["workspace"], request_id, operation, arguments, route)
        if previous is not None:
            return previous.get("result") or failure(
                operation,
                request_id,
                "OUTCOME_UNKNOWN",
                "Request is already reserved; query it instead of resubmitting",
                retryable=False,
            )
        receipt_workspace = config["workspace"]
        return None

    try:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", request_id):
            raise ValueError("request_id must contain 1-64 ASCII letters/digits/underscore/hyphen")
        contracts = {
            item["name"]: item
            for item in json.loads((root / "tools.json").read_text(encoding="utf-8"))
        }
        if operation not in contracts:
            raise ValueError("Unknown operation")
        check(arguments, contracts[operation]["inputSchema"])
        if operation == "rs_environment":
            selected = (
                resolve_installation(explicit=arguments["installation"])
                if arguments.get("installation")
                else installation(root)
            )
            result = inspect(selected)
            return {"ok": True, "operation": operation, "request_id": request_id, "result": result}
        if operation == "rs_capabilities":
            result = json.loads((root / "capabilities.json").read_text(encoding="utf-8"))
            return {"ok": True, "operation": operation, "request_id": request_id, "result": result}
        if operation == "rs_plan_text":
            return {
                "ok": True,
                "operation": operation,
                "request_id": request_id,
                "result": planning.text_plan(**arguments),
            }
        config = settings(root)
        readonly = {
            "rs_health",
            "rs_request_status",
            "rs_simulation_status",
            "rs_simulation_stop",
            "rs_controller_disconnect",
            "rs_station_summary",
            "rs_path_read",
            "rs_component_read",
            "rs_controller_status",
            "rs_runtime_diagnostics",
            "rs_frame_diagnostics",
            "rs_library_list",
            "rs_diagnostics",
            "rs_collision_check",
            "rs_controller_catalog",
            "rs_plan_export",
        }
        if not config.get("allow_offline_writes", False) and operation not in readonly:
            return failure(
                operation,
                request_id,
                "ACCESS_DENIED",
                "Offline writes are disabled; explicitly enable them in the private candidate configuration",
            )
        if operation == "rs_plan_export":
            plan = planning.validate(arguments["plan"])
            directory = planning.inside(config["workspace"], arguments["directory"])
            directory.mkdir(parents=True, exist_ok=False)
            (directory / "path.json").write_text(
                json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            (directory / "path.mod").write_text(planning.rapid_draft(plan), encoding="utf-8")
            return {
                "ok": True,
                "operation": operation,
                "request_id": request_id,
                "result": {"directory": str(directory), "abb_compiled": False},
            }
        if operation == "rs_request_status":
            recorded = journal.read(config["workspace"], arguments["request_id"])
            if recorded is not None:
                stored = recorded.get("result")
                if stored and stored.get("error", {}).get("code") != "OUTCOME_UNKNOWN":
                    return stored
                if recorded.get("route") == "worker":
                    return failure(
                        operation,
                        request_id,
                        "OUTCOME_UNKNOWN",
                        "Worker request has no confirmed outcome; inspect its private receipt/output before retry",
                        retryable=False,
                    )
        reserved_controls = {
            "rs_request_status",
            "rs_simulation_status",
            "rs_simulation_stop",
            "rs_controller_disconnect",
        }
        if operation not in reserved_controls:
            try:
                assets.verify(root)
            except ValueError as error:
                return failure(operation, request_id, "BRIDGE_ASSETS_MISMATCH", str(error))
        if operation in ("rs_controller_create", "rs_controller_catalog"):
            if operation == "rs_controller_create":
                replay = reserve(config, "worker")
                if replay is not None:
                    return replay
            result = provision(root, config, operation, arguments)
            result.update(operation=operation, request_id=request_id)
            return finish(result)
        if operation in ("rs_path_create", "rs_path_update_points"):
            planning.validate(
                {
                    "name": arguments["name"],
                    "points": arguments["points"],
                    "quaternion_wxyz": arguments["quaternion_wxyz"],
                    "speed_mm_s": arguments.get("speed_mm_s", 50),
                }
            )
        request = {
            "operation": operation,
            "arguments": arguments,
            "request_id": request_id,
            "token": config["token"],
        }
        payload = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
        if len(payload) > 1024 * 1024:
            raise ValueError("Request exceeds 1 MiB")
        if operation not in readonly:
            replay = reserve(config, "native")
            if replay is not None:
                return replay
        with socket.create_connection(("127.0.0.1", config["port"]), timeout=3) as connection:
            connection.settimeout(35)
            sent = True
            connection.sendall(payload)
            with connection.makefile("rb") as reader:
                raw = reader.readline(RESPONSE_LIMIT + 1)
            if not raw or len(raw) > RESPONSE_LIMIT:
                raise RuntimeError("Missing or oversized native response")
            try:
                value = json.loads(raw)
            except ValueError:
                raise SubmittedOutcomeUnknown(
                    "Native response was malformed after submission; query the same request ID"
                ) from None
            if not isinstance(value, dict) or not isinstance(value.get("ok"), bool):
                raise SubmittedOutcomeUnknown("Invalid native response after submission")
            expected_id = (
                arguments.get("request_id")
                if operation == "rs_request_status" and value["ok"]
                else request_id
            )
            if value.get("request_id") != expected_id or (
                operation != "rs_request_status" and value.get("operation") != operation
            ):
                if value.get("error", {}).get("code") == "UNAUTHORIZED":
                    return failure(
                        operation,
                        request_id,
                        "UNAUTHORIZED",
                        "Bridge credential differs from the selected settings; verify the installed candidate and configuration",
                    )
                raise SubmittedOutcomeUnknown(
                    "Native response identity does not match the submitted request"
                )
            if (
                operation == "rs_request_status"
                and value["ok"]
                and journal.read(config["workspace"], str(expected_id)) is not None
            ):
                journal.complete(config["workspace"], str(expected_id), value)
            return finish(value)
    except journal.RequestConflict as error:
        return failure(operation, request_id, "REQUEST_ID_CONFLICT", str(error))
    except journal.ReceiptPending as error:
        return failure(operation, request_id, "OUTCOME_UNKNOWN", str(error), retryable=False)
    except DiscoveryError as error:
        return finish_failure(
            operation, request_id, error.code, str(error), candidates=error.candidates
        )
    except SubmittedOutcomeUnknown as error:
        return finish_failure(operation, request_id, "OUTCOME_UNKNOWN", str(error), retryable=False)
    except FileExistsError as error:
        return finish_failure(operation, request_id, "OUTPUT_EXISTS", str(error))
    except FileNotFoundError as error:
        return finish_failure(operation, request_id, "LOCAL_FILE_MISSING", str(error))
    except (ValueError, KeyError, TypeError) as error:
        return finish_failure(operation, request_id, "INVALID_ARGUMENT", str(error))
    except TimeoutError as error:
        return finish_failure(
            operation,
            request_id,
            "OUTCOME_UNKNOWN" if sent else "OPERATION_TIMEOUT",
            str(error),
            retryable=False,
        )
    except (OSError, RuntimeError, IndexError) as error:
        return finish_failure(
            operation,
            request_id,
            "OUTCOME_UNKNOWN" if sent else "BRIDGE_UNAVAILABLE",
            str(error),
            retryable=False,
        )
