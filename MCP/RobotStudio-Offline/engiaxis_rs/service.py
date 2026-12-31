"""Public operations with explicit errors, bounded IPC and no automatic retries."""

import json
import re
import socket
import subprocess
import uuid
from pathlib import Path
from typing import Any

from . import assets, planning
from .config import installation, settings
from .contracts import check
from .environment import inspect

ROOT = Path(__file__).resolve().parents[1]
RESPONSE_LIMIT = 4 * 1024 * 1024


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
    command = [str(root / "prebuilt/VcProvisioner.exe"), str(root / "local-settings.json")]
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
        process.communicate(timeout=10)
        raise TimeoutError(
            "Provisioning worker terminated; partial output must be inspected"
        ) from None
    if not stdout.strip():
        raise RuntimeError("Native worker returned no structured response")
    value = json.loads(stdout.strip().splitlines()[-1])
    if not isinstance(value, dict) or not isinstance(value.get("ok"), bool):
        raise RuntimeError("Invalid native worker response")
    if process.returncode and value["ok"]:
        raise RuntimeError("Native worker exit code conflicts with its result")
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
            result = inspect(arguments.get("installation") or str(installation(root)))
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
        try:
            assets.verify(root)
        except ValueError as error:
            return failure(operation, request_id, "BRIDGE_ASSETS_MISMATCH", str(error))
        if operation in ("rs_controller_create", "rs_controller_catalog"):
            result = provision(root, config, operation, arguments)
            result.update(operation=operation, request_id=request_id)
            return result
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
        with socket.create_connection(("127.0.0.1", config["port"]), timeout=3) as connection:
            connection.settimeout(35)
            sent = True
            connection.sendall(payload)
            with connection.makefile("rb") as reader:
                raw = reader.readline(RESPONSE_LIMIT + 1)
            if not raw or len(raw) > RESPONSE_LIMIT:
                raise RuntimeError("Missing or oversized native response")
            value = json.loads(raw)
            if not isinstance(value, dict) or not isinstance(value.get("ok"), bool):
                raise RuntimeError("Invalid native response")
            return value
    except FileExistsError as error:
        return failure(operation, request_id, "OUTPUT_EXISTS", str(error))
    except FileNotFoundError as error:
        return failure(operation, request_id, "LOCAL_FILE_MISSING", str(error))
    except (ValueError, KeyError, TypeError) as error:
        return failure(operation, request_id, "INVALID_ARGUMENT", str(error))
    except TimeoutError as error:
        return failure(
            operation,
            request_id,
            "OUTCOME_UNKNOWN" if sent else "OPERATION_TIMEOUT",
            str(error),
            retryable=False,
        )
    except (OSError, RuntimeError, IndexError) as error:
        return failure(
            operation,
            request_id,
            "OUTCOME_UNKNOWN" if sent else "BRIDGE_UNAVAILABLE",
            str(error),
            retryable=False,
        )
