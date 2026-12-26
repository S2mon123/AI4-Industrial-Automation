"""Private JSON-lines protocol. Vendor output is isolated from protocol stdout."""

import json
import os
import sys

from .config import Config
from .contracts import validate_call
from .errors import BridgeError, native_error
from .native import NativeSession


def main():
    protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr
    session = None
    try:
        for line in sys.stdin:
            request = {}
            try:
                if len(line) > 1_000_000:
                    raise BridgeError("REQUEST_TOO_LARGE", "Worker request exceeds 1 MB")
                request = json.loads(line)
                name, arguments = request["name"], request["arguments"]
                if name == "__connect__":
                    if session is not None:
                        raise BridgeError(
                            "ALREADY_CONNECTED", "Create a fresh process to reconnect"
                        )
                    session = NativeSession(Config(**arguments))
                    result = session.connect()
                else:
                    validate_call(name, arguments)
                    if session is None or session.adapter is None:
                        raise BridgeError("NOT_CONNECTED", "Initialize the native session")
                    result = session.adapter.dispatch(name, arguments)
                response = {"id": request["id"], "ok": True, "result": result}
            except BridgeError as exc:
                response = {"id": request.get("id"), "ok": False, "error": exc.as_dict()}
            except Exception as exc:
                response = {
                    "id": request.get("id"),
                    "ok": False,
                    "error": native_error(exc).as_dict(),
                }
            protocol.write(json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n")
    finally:
        if session:
            session.close()
        protocol.close()


if __name__ == "__main__":
    main()
