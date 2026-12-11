"""Exercise this plugin through real MCP stdio and a loopback Modbus simulator."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]


def read_exact(socket, amount):
    data = b""
    while len(data) < amount:
        chunk = socket.recv(amount - len(data))
        if not chunk:
            return None
        data += chunk
    return data


class Simulator(socketserver.BaseRequestHandler):
    def handle(self):
        while header := read_exact(self.request, 7):
            transaction, protocol, length, unit = struct.unpack(">HHHB", header)
            frame = read_exact(self.request, length - 1)
            assert protocol == 0 and frame is not None
            code, first, value = struct.unpack(">BHH", frame)
            self.server.calls.append((code, first, value))
            if first == 12 and code == 3:
                pdu = bytes((0x83, 2))
            elif code == 3:
                words = [1, 0xFFFB][:value]
                pdu = bytes((3, len(words)*2)) + struct.pack(">" + "H"*len(words), *words)
            elif code == 6:
                if getattr(self.server, "lose_echo", None) == first:
                    return
                pdu = frame
            else:
                raise AssertionError(f"unexpected request: {frame.hex()}")
            self.request.sendall(struct.pack(">HHHB", transaction, 0, len(pdu)+1, unit) + pdu)


@contextmanager
def mcp(profile, extra=()):
    env = {**os.environ, "SIEMENS_UPPER_PROFILE": str(profile), "SIEMENS_UPPER_PYTHON": sys.executable}
    with subprocess.Popen([sys.executable, str(ROOT/"launch.py"), *extra], env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as proc:
        count = 0
        def send(method, params=None, wait=True):
            nonlocal count
            count += 1
            msg = dict(jsonrpc="2.0", method=method, params=params or {})
            if wait:
                msg["id"] = count
            proc.stdin.write(json.dumps(msg)+"\n")
            proc.stdin.flush()
            if wait:
                item = json.loads(proc.stdout.readline())
                assert item.get("id")==count and "result" in item, item
                return item["result"]
        def call(name, **args):
            reply = send("tools/call", {"name":name,"arguments":args})
            if reply.get("isError"):
                raise ValueError(reply["content"][0]["text"])
            if "structuredContent" in reply:
                return reply["structuredContent"]
            return json.loads(reply["content"][0]["text"])
        send("initialize", {"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"upper-smoke","version":"1"}})
        send("notifications/initialized", wait=False)
        yield call, {t["name"] for t in send("tools/list")["tools"]}
        proc.stdin.close()
        assert proc.wait(timeout=10)==0


def smoke():
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Simulator) as server:
        server.calls = []
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        with tempfile.TemporaryDirectory() as tmp:
            loc = Path(tmp)
            profile = loc/"profile.json"
            profile.write_text(json.dumps({"contract": str(ROOT/"examples"/"contract.json"),
                               "modbus":{"host":"127.0.0.1","port":server.server_address[1],"unit":1}}))
            with mcp(profile) as (call, tools):
                assert "upper_apply_writes" not in tools
                environment = call("upper_environment")
                assert environment["python"]["packages"]["pymodbus"]
                assert set(environment) >= {"dotnet", "visual_studio", "application"}
                starter = call("upper_new_winforms_starter", output_directory=str(loc/"starter"))
                assert Path(starter["project"]).is_file() and starter["data_source"] == "simulation"
                assert call("upper_health")["groups"]==["status","commands"] and not server.calls
                assert call("upper_decode_s7_inputs",hex_bytes="01")["inputs"]=={"InputA":True,"InputB":True}
                assert call("upper_decode_s7_inputs",hex_bytes="00",start_byte=1)["inputs"]=={"InputA":None,"InputB":None}
                bindings = call("upper_check_bindings",bindings=[{"control":"Status","signal":"InputA","channel":"holding"}])
                if isinstance(bindings,dict): bindings=bindings["result"]
                assert not bindings[0]["valid"]
                assert not call("upper_plan_writes",writes=[{"signal":"RequestCode","value":4}])["sent"]
                assert not server.calls
                report = call("upper_read_snapshot")["groups"]
                assert report["status"]["signals"]["MeasuredValue"]["value"]==-0.5
                assert report["status"]["signals"]["DeviceReady"]["value"] is True
                assert report["commands"]["status"]=="unknown" and report["commands"]["signals"] is None
                assert server.calls==[(3,10,2),(3,12,2)]
            with mcp(profile, ["--allow-write"]) as (call, tools):
                assert "upper_apply_writes" in tools
                try:
                    call("upper_apply_writes", writes=[{"signal":"RequestCode","value":4},{"signal":"Completion","value":1}])
                except ValueError:
                    pass
                else:
                    raise AssertionError("invalid write passed")
                assert len(server.calls)==2
                result=call("upper_apply_writes",writes=[{"signal":"Completion","value":0},{"signal":"RequestCode","value":4}])
                assert result["status"]=="confirmed" and server.calls[-2:]==[(6,13,0),(6,12,4)]
                server.lose_echo = 12
                partial = call("upper_apply_writes",writes=[{"signal":"Completion","value":0},{"signal":"RequestCode","value":4}])
                assert partial["status"]=="unknown" and [x["signal"] for x in partial["confirmed"]]==["Completion"]
                count = len(server.calls)
                try:
                    call("upper_apply_writes",writes=[{"signal":"RequestCode","value":4}])
                except ValueError:
                    pass
                else:
                    raise AssertionError("uncertain write was retried")
                assert len(server.calls)==count
        server.shutdown()
        worker.join(timeout=3)
    print("MCP, loopback Modbus read/write order, ownership, S7 snapshot and bindings passed.")


if __name__ == "__main__":
    smoke()
