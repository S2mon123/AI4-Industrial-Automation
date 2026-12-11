"""Read-only HMI preview bound to the same loopback snapshot as WinForms."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def render(path,bindings):
    unknown = {b["control"]:b["badQuality"] for b in bindings}
    try:
        row=json.loads(path.read_text(encoding="utf-8"))
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(row["at"])).total_seconds()
        if row["quality"]!="ok" or not 0<=age<1:
            return unknown
        values={b["control"]:row["signals"][b["tag"]] for b in bindings}
        if any(type(v) is not int or v not in (0,1) for v in values.values()):
            return unknown
        return values
    except (OSError,ValueError,KeyError,TypeError):
        return unknown

if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("snapshot",type=Path)
    cli.add_argument("--once",action="store_true")
    args=cli.parse_args()
    bindings=json.loads((ROOT/"examples/demo-bindings.json").read_text(encoding="utf-8"))
    if args.once:
        print(json.dumps(render(args.snapshot,bindings),ensure_ascii=False))
    else:
        import tkinter as tk
        window=tk.Tk()
        window.title("DEMO 信号监视 · 只读")
        labels={}
        for i,binding in enumerate(bindings):
            key=binding["control"]
            tk.Label(window,text=key,anchor="w").grid(row=i,column=0,sticky="w")
            labels[key]=tk.Label(window,width=10)
            labels[key].grid(row=i,column=1)
        def refresh():
            for key,value in render(args.snapshot,bindings).items():
                labels[key].configure(text=value)
            window.after(200,refresh)
        refresh()
        window.mainloop()
