"""Private durable mutation receipts. Reconciliation never resubmits an unknown mutation."""

import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any

from .planning import inside


class RequestConflict(ValueError):
    pass


class ReceiptPending(RuntimeError):
    pass


def receipt_path(workspace: str, request_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", request_id):
        raise ValueError(
            "Receipt request ID must contain 1-64 ASCII letters/digits/underscore/hyphen"
        )
    return inside(workspace, "requests/" + request_id + ".json")


def read(workspace: str, request_id: str) -> dict[str, Any] | None:
    path = receipt_path(workspace, request_id)
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(value, dict)
            or value.get("request_id") != request_id
            or value.get("phase") not in {"submitted", "completed"}
            or value.get("route") not in {"worker", "native"}
            or not isinstance(value.get("fingerprint"), str)
            or (value.get("result") is not None and not isinstance(value["result"], dict))
        ):
            raise ValueError("Invalid receipt shape")
        return value
    except ValueError:
        raise ReceiptPending(
            "Receipt is incomplete or damaged; inspect it before any resubmission"
        ) from None


def reserve(
    workspace: str, request_id: str, operation: str, arguments: dict[str, Any], route: str
) -> dict[str, Any] | None:
    path = receipt_path(workspace, request_id)
    fingerprint = hashlib.sha256(
        json.dumps(
            {"operation": operation, "arguments": arguments},
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "version": "0.3.1",
        "request_id": request_id,
        "operation": operation,
        "route": route,
        "fingerprint": fingerprint,
        "phase": "submitted",
        "result": None,
    }
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
        return None
    except FileExistsError:
        previous = read(workspace, request_id)
        if (
            previous is None
            or previous.get("fingerprint") != fingerprint
            or previous.get("route") != route
        ):
            raise RequestConflict(
                "Request ID was already reserved for different arguments or transport"
            ) from None
        return previous


def complete(workspace: str, request_id: str, result: dict[str, Any]) -> None:
    path = receipt_path(workspace, request_id)
    record = read(workspace, request_id)
    if record is None:
        raise RuntimeError("Mutation receipt reservation is missing")
    record.update(phase="completed", result=result)
    temporary = path.with_name(path.name + ".pending-" + secrets.token_hex(6))
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
