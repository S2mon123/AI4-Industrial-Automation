"""Run the original MCP launcher against a two-slot Modbus TCP simulation."""
import json
from pathlib import Path
import socketserver
import struct
import tempfile
import threading
import time
from smoke import ROOT, mcp, read_exact

class Demo(socketserver.BaseRequestHandler):
    def handle(self):
        while header := read_exact(self.request, 7):
            tid, _, length, unit = struct.unpack(">HHHB",header)
            frame = read_exact(self.request,length-1)
            code, offset, count = struct.unpack(">BHH",frame)
            server = self.server
            if code == 6:
                server.writes.append((offset,count))
                server.words[offset-100] = count
                if server.drop:
                    return
                pdu = frame
            elif server.fail:
                pdu = bytes([0x83,2])
            else:
                if not getattr(server,"frozen",False):
                    server.words[11] = int(time.monotonic()*20) % 2
                words = server.words[offset-100:offset-100+count]
                pdu = bytes([3,len(words)*2])+struct.pack(">"+"H"*len(words),*words)
            self.request.sendall(struct.pack(">HHHB",tid,0,len(pdu)+1,unit)+pdu)

def denied(fn, **kwargs):
    try:
        fn(**kwargs)
    except ValueError:
        return
    raise AssertionError("unexpected success")

def main():
    with socketserver.ThreadingTCPServer(("127.0.0.1",0),Demo) as s, tempfile.TemporaryDirectory() as temp:
        s.words = [0]*13
        s.writes = []
        s.fail = s.drop = False
        threading.Thread(target=s.serve_forever,daemon=True).start()
        profile = Path(temp)/"profile.json"
        config = json.loads((ROOT/"examples/demo-profile.json").read_text())
        config["contract"] = str(ROOT/"examples/demo-registers.json")
        config["modbus"]["port"] = s.server_address[1]
        profile.write_text(json.dumps(config))
        with mcp(profile) as (call, names):
            assert "upper_demo_start" not in names
            s.fail = True
            assert call("upper_read_snapshot")["groups"]["demo"]["signals"] is None
            s.fail = False
        with mcp(profile,["--allow-write"]) as (call,names):
            start = lambda **args: call("upper_demo_start",**args)
            result = lambda i: call("upper_demo_result",slot=i)["phase"]
            assert "upper_apply_writes" not in names
            denied(start,command=7,slot=1)
            assert start(command=1,slot=1)["transport"] == "unsent"
            s.words[0:2] = [1,1]
            assert start(command=1,slot=1)["transport"] == "unsent" and not s.writes
            s.words[1] = 0
            s.frozen = True
            assert start(command=1,slot=1)["transport"] == "unsent" and not s.writes
            assert call("upper_read_snapshot")["groups"]["demo"]["status"] == "unknown"
            s.frozen = False
            assert start(command=1,slot=1)["transport"] == "confirmed"
            assert result(1) == "pending"
            s.words[4:6] = [1,1]
            assert result(1) == "accepted"
            s.words[6] = 1
            assert result(1) == "completed"
            assert start(command=1,slot=2)["transport"] == "confirmed"
            assert result(2) == "pending"  # first slot still has its result
            time.sleep(5.1)
            s.words[8:11] = [1,1,1]
            assert result(2) == "unknown"
            denied(start,command=1,slot=2)
            assert s.writes == [(103,1),(107,1)]
        s.words = [1]+[0]*12
        s.drop = True
        with mcp(profile,["--allow-write"]) as (call,names):
            assert call("upper_demo_start",command=1,slot=1)["transport"] == "unknown"
            denied(lambda:call("upper_demo_start",command=1,slot=2))
            assert len(s.writes) == 3
        s.shutdown()
    print("PASS real MCP stdio + loopback: read-only, bad read, invalid/fault/not ready, transport, accepted, completed, mismatched/late result, unknown write, no resend")

if __name__ == "__main__":
    main()
