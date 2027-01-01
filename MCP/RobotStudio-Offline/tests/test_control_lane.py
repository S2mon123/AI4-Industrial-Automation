import io
import json
import threading
from unittest.mock import patch

from engiaxis_rs import stdio


def test_stop_has_reserved_capacity_when_work_lane_is_full():
    cancelled = threading.Event()

    def dispatch(name, arguments):
        if name == "rs_simulation_stop":
            cancelled.set()
            return {"ok": True, "result": {"stopped": True}}
        assert cancelled.wait(3), "Stop was blocked by ordinary work requests"
        return {"ok": True, "result": {}}

    messages = [
        {
            "jsonrpc": "2.0",
            "id": n,
            "method": "tools/call",
            "params": {"name": "rs_path_validate", "arguments": {}},
        }
        for n in range(8)
    ]
    messages.append(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {"name": "rs_simulation_stop", "arguments": {}},
        }
    )
    source = io.TextIOWrapper(io.BytesIO("".join(json.dumps(m) + "\n" for m in messages).encode()))
    target = io.StringIO()
    with (
        patch("sys.stdin", source),
        patch("sys.stdout", target),
        patch.object(stdio, "dispatch", dispatch),
    ):
        stdio.serve()
    replies = [json.loads(line) for line in target.getvalue().splitlines()]
    stop = next(reply for reply in replies if reply["id"] == 99)
    assert not stop["result"]["isError"]
    assert any("error" in reply for reply in replies)
