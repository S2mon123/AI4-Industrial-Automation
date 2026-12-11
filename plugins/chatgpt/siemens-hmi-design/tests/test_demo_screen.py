import json
from datetime import datetime,timezone,timedelta
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from demo_screen import ROOT,render

bindings=json.loads((ROOT/"examples/demo-bindings.json").read_text(encoding="utf8"))
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"snapshot.json"
    unknown={b["control"]:"未知" for b in bindings}
    assert render(path,bindings)==unknown
    now=datetime.now(timezone.utc)
    row=dict(at=now.isoformat(),quality="ok",signals={b["tag"]:int(b["tag"]=="Ready") for b in bindings})
    path.write_text(json.dumps(row))
    assert render(path,bindings)["Demo_Ready"]==1
    for key,value in [("at",(now-timedelta(seconds=2)).isoformat()),("quality","unknown"),("signals",{})]:
        path.write_text(json.dumps({**row,key:value}))
        assert render(path,bindings)==unknown
print("PASS HMI preview bindings, missing, stale, bad quality and incomplete readback")
