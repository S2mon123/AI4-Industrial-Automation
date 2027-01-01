"""Bounded JSON-RPC stdio frontend; independent requests can cancel an active run."""

import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .config import VERSION
from .service import ROOT, dispatch

PROTOCOLS = {"2024-11-05", "2025-03-26", "2025-06-18"}


def response(req: dict[str, Any]) -> dict[str, Any]:
    identity = req.get("id")
    try:
        if req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
            raise ValueError("Invalid JSON-RPC request")
        if "params" in req and not isinstance(req["params"], dict):
            raise ValueError("JSON-RPC params must be an object")
        method = req["method"]
        if method == "initialize":
            requested = req.get("params", {}).get("protocolVersion")
            result = {
                "protocolVersion": requested if requested in PROTOCOLS else "2025-06-18",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "engiaxis-robotstudio-offline", "version": VERSION},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": json.loads((ROOT / "tools.json").read_text(encoding="utf-8"))}
        elif method == "tools/call":
            params = req["params"]
            value = dispatch(params["name"], params.get("arguments", {}))
            result = {
                "content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}],
                "isError": not value["ok"],
            }
        else:
            return {
                "jsonrpc": "2.0",
                "id": identity,
                "error": {"code": -32601, "message": "Method not found"},
            }
        return {"jsonrpc": "2.0", "id": identity, "result": result}
    except (KeyError, TypeError, ValueError) as error:
        return {"jsonrpc": "2.0", "id": identity, "error": {"code": -32602, "message": str(error)}}


def serve() -> None:
    output_lock = threading.Lock()
    work_slots = threading.BoundedSemaphore(6)
    control_slots = threading.BoundedSemaphore(2)

    def emit(value: dict[str, Any]) -> None:
        with output_lock:
            print(json.dumps(value, ensure_ascii=False), flush=True)

    def handle(req: dict[str, Any], slots: threading.BoundedSemaphore) -> None:
        try:
            emit(response(req))
        except Exception:
            emit(
                {
                    "jsonrpc": "2.0",
                    "id": req.get("id"),
                    "error": {"code": -32603, "message": "Internal server error"},
                }
            )
        finally:
            slots.release()

    with ThreadPoolExecutor(max_workers=8) as executor:
        while raw := sys.stdin.buffer.readline(1024 * 1024 + 1):
            try:
                if len(raw) > 1024 * 1024:
                    raise ValueError("Request too large")
                req = json.loads(raw)
                if not isinstance(req, dict):
                    raise ValueError("Expected an object")
                if "id" not in req:
                    continue
                params = req.get("params")
                op = params.get("name") if isinstance(params, dict) else None
                slots = (
                    control_slots
                    if op
                    in {
                        "rs_health",
                        "rs_request_status",
                        "rs_simulation_status",
                        "rs_simulation_stop",
                        "rs_controller_disconnect",
                    }
                    else work_slots
                )
                if not slots.acquire(blocking=False):
                    emit(
                        {
                            "jsonrpc": "2.0",
                            "id": req["id"],
                            "error": {"code": -32000, "message": "Server busy"},
                        }
                    )
                    continue
                executor.submit(handle, req, slots)
            except (ValueError, UnicodeError):
                emit(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": "Invalid JSON"},
                    }
                )
