"""Execute the actual offline example's contact/coil plan as Boolean scans."""
import json
from pathlib import Path

plan = json.loads((Path(__file__).resolve().parents[1]/"examples/v21-lad/offline-example.json").read_text())
def scan(state, **changes):
    state.update(changes)
    for rung in plan["blocks"][0]["rungs"]:
        active = any(all(bool(state.get(c["tag"])) != c["closed"] for c in branch) for branch in rung["branches"])
        if rung["action"] == "coil":
            state[rung["target"]] = active
        elif active:
            state[rung["target"]] = {"set":True,"reset":False}[rung["action"]]

for ready,fault in [(0,0),(1,1),(1,0)]:
    state = {}
    scan(state, Ready=ready,Fault=fault,Request1=True,Finish1=False)
    expected = ready and not fault
    assert state.get("Accepted1",False) == expected and not state.get("Result1") and state["Seen1"]
    scan(state,Ready=True,Fault=False,Finish1=True)
    assert state.get("Result1",False) == expected and not state.get("Result2")
state = {}
scan(state,Ready=True,Request2=True)
scan(state,Fault=True,Finish2=True)
scan(state,Fault=False)
assert not state["Accepted2"] and not state.get("Result2")
state = {}
scan(state,Ready=True,Request1=True)
scan(state,Finish1=True,Request2=True)
scan(state)
assert state["Result1"] and state["Accepted2"] and not state.get("Result2")
scan(state,Finish2=True)
assert state["Result2"]
print("PASS offline LAD scan simulation (no native compiler)")
