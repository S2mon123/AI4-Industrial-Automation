"""Publish loopback MCP status for WinForms. Output must be a new JSON file."""
import argparse
import json
import os
from pathlib import Path
import socketserver
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from demo_loopback import Demo, mcp

def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("snapshot",type=Path)
    cli.add_argument("plc_plan",type=Path,help="PLC examples/v21-lad/offline-example.json")
    args = cli.parse_args()
    plan = json.loads(args.plc_plan.read_text())
    names = [f["name"] for f in json.loads((ROOT/"examples/demo-registers.json").read_text())["fields"]]
    with args.snapshot.open("x",encoding="utf-8") as out:
        json.dump({"quality":"unknown"},out)
    with socketserver.ThreadingTCPServer(("127.0.0.1",0),Demo) as server, tempfile.TemporaryDirectory() as temp:
        server.words = [1]+[0]*12
        server.fail = server.drop = False
        server.writes = []
        threading.Thread(target=server.serve_forever,daemon=True).start()
        profile = Path(temp)/"demo.json"
        config = json.loads((ROOT/"examples/demo-profile.json").read_text())
        config["modbus"]["port"] = server.server_address[1]
        config["contract"] = str(ROOT/"examples/demo-registers.json")
        profile.write_text(json.dumps(config))
        try:
            with mcp(profile,["--allow-write"]) as (call,_):
                for tick in range(32):
                    if tick == 4:
                        transport = call("upper_demo_start",command=1,slot=1)["transport"]
                    if tick == 15:
                        server.words[2] = 1
                    if tick >= 9:
                        state = dict(zip(names,server.words,strict=True))
                        for rung in plan["blocks"][0]["rungs"]:
                            active = any(all(bool(state[c["tag"]]) != c["closed"] for c in branch) for branch in rung["branches"])
                            if rung["action"] == "coil":
                                state[rung["target"]] = int(active)
                            elif active:
                                state[rung["target"]] = {"set":1,"reset":0}[rung["action"]]
                        server.words[:] = [state[name] for name in names]
                    phase = call("upper_demo_result",slot=1)["phase"] if tick>=4 else "idle"
                    group = call("upper_read_snapshot")["groups"]["demo"]
                    message = dict(at=datetime.now(timezone.utc).isoformat(),quality=group["status"],
                                   phase=phase,transport=transport if tick>=4 else "unsent",
                                   signals={k:v["value"] for k,v in group["signals"].items()})
                    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=args.snapshot.parent,delete=False) as out:
                        json.dump(message,out)
                    os.replace(out.name,args.snapshot)
                    print(tick, message["transport"], phase, flush=True)
                    time.sleep(.12)
        finally:
            server.shutdown()

if __name__ == "__main__":
    main()
