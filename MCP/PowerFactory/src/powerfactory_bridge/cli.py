"""Command-line entry point backed by the shared Controller."""

import argparse
import json
import sys
from pathlib import Path

from .config import Config
from .contracts import TOOLS
from .controller import Controller
from .errors import BridgeError
from .workspace import initialize


def print_json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def run_session(controller, source, destination):
    """Serve JSON lines for a persistent CLI session without evaluating user code."""
    for line in source:
        request_id = None
        try:
            if len(line) > 1_000_000:
                raise BridgeError("REQUEST_TOO_LARGE", "CLI request exceeds one million characters")
            request = json.loads(line)
            if (
                not isinstance(request, dict)
                or set(request) - {"id", "tool", "arguments"}
                or "tool" not in request
            ):
                raise BridgeError("INVALID_REQUEST", "Expected id, tool, and optional arguments")
            request_id = request.get("id")
            if request_id is not None and type(request_id) not in (str, int):
                request_id = None
                raise BridgeError("INVALID_REQUEST", "Request id must be a string or integer")
            response = controller.call(request["tool"], request.get("arguments", {}))
        except (BridgeError, ValueError, TypeError) as exc:
            error = (
                exc if isinstance(exc, BridgeError) else BridgeError("INVALID_REQUEST", str(exc))
            )
            response = {"ok": False, "error": error.as_dict()}
        destination.write(
            json.dumps({"id": request_id, **response}, ensure_ascii=True, allow_nan=False) + "\n"
        )
        destination.flush()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pfbridge")
    parser.add_argument("--config", help="Configuration JSON, otherwise PFBRIDGE_CONFIG")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("health", help="Inspect the environment without starting PowerFactory")
    sub.add_parser("tools", help="Print tool contracts")
    sub.add_parser("session", help="Serve persistent JSON-lines requests on stdin/stdout")
    init = sub.add_parser(
        "workspace-init", help="Mark a new empty local workspace for offline tests"
    )
    init.add_argument("directory")
    call = sub.add_parser(
        "call", help="Execute one tool. Native tools require a batch starting with pf_connect"
    )
    call.add_argument("tool")
    call.add_argument("--args", default="{}", help="JSON object")
    batch = sub.add_parser("batch", help="Execute a JSON array of tool calls in one native session")
    batch.add_argument("file")
    args = parser.parse_args(argv)
    controller = None
    try:
        if args.command == "workspace-init":
            print_json({"ok": True, "result": initialize(args.directory)})
            return 0
        if args.command == "tools":
            print_json(
                {
                    name: {
                        "description": tool.description,
                        "inputSchema": tool.schema,
                        "readOnlyHint": tool.read_only,
                    }
                    for name, tool in TOOLS.items()
                }
            )
            return 0
        controller = Controller(Config.load(args.config))
        if args.command == "session":
            return run_session(controller, sys.stdin, sys.stdout)
        if args.command == "health":
            result = controller.call("pf_health")
            print_json(result)
            return 0 if result["ok"] else 1
        if args.command == "call":
            calls = [{"tool": args.tool, "arguments": json.loads(args.args)}]
        else:
            calls = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
            if not isinstance(calls, list) or len(calls) > 1000:
                raise BridgeError(
                    "INVALID_BATCH", "Expected an array containing at most 1000 calls"
                )
        results = []
        for entry in calls:
            if (
                not isinstance(entry, dict)
                or set(entry) - {"tool", "arguments"}
                or "tool" not in entry
            ):
                raise BridgeError("INVALID_BATCH", "Each call needs tool and optional arguments")
            response = controller.call(entry["tool"], entry.get("arguments", {}))
            results.append(response)
            if not response["ok"]:
                print_json(results if args.command == "batch" else response)
                return 1
        print_json(results if args.command == "batch" else results[0])
        return 0
    except (BridgeError, OSError, ValueError, TypeError) as exc:
        error = exc if isinstance(exc, BridgeError) else BridgeError("INPUT_ERROR", str(exc))
        print_json({"ok": False, "error": error.as_dict()})
        return 1
    finally:
        if controller:
            controller.close()


if __name__ == "__main__":
    sys.exit(main())
