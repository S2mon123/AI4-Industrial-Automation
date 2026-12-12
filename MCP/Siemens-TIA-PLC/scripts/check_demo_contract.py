"""Validate the three unpacked package directories, in PLC/HMI/upper order."""
import argparse
import json
from xml.etree import ElementTree as ET
from pathlib import Path

def read(root, file):
    return json.loads((root/"examples"/file).read_text(encoding="utf-8-sig"))

def check(plc,hmi,upper):
    c = read(plc,"demo-contract.json")
    if c != read(hmi,"demo-contract.json") or c != read(upper,"demo-contract.json"):
        raise ValueError("contract copies differ")
    rows = c["signals"]
    for key in ("symbol","address","offset","hmi","upper"):
        if len({r[key] for r in rows}) != len(rows):
            raise ValueError("duplicate "+key)
    if c["commands"] != {"START":1} or c["quality"]["stale_ms"] != 1000:
        raise ValueError("unsupported handshake version")
    for r in rows:
        if r["values"] != [0,1] or r["type"] != "Bool":
            raise ValueError("invalid DEMO signal type or values")
    tags = read(plc,"v21-lad/offline-example.json")["tags"]
    bindings = read(hmi,"demo-bindings.json")
    native = ET.parse(hmi/"examples/Demo_Handshake.xml")
    links = {}
    for field in native.iter("Hmi.Screen.IOField"):
        name = field.findtext("AttributeList/ObjectName")
        if name in links or field.findtext("AttributeList/Mode") != "Output":
            raise ValueError("duplicate or writable screen control")
        dynamic = field.find("ObjectList/Hmi.Dynamic.TagConnection")
        links[name] = (dynamic.findtext("AttributeList/Name"), dynamic.findtext("LinkList/Tag/Name"))
    if links != {b["control"]:(b["property"],b["tag"]) for b in bindings}:
        raise ValueError("native screen and HMI binding declarations differ")
    registers = read(upper,"demo-registers.json")
    expected = [{"name":r["symbol"],"address":r["address"],"type":r["type"]} for r in rows]
    if expected != tags:
        raise ValueError("PLC tag mismatch")
    for r,b,f in zip(rows,bindings,registers["fields"],strict=True):
        if b != dict(control=r["hmi"],property="ProcessValue",tag=r["symbol"],type=r["type"],access="read",badQuality="未知"):
            raise ValueError("HMI binding mismatch: "+r["symbol"])
        writable = r["writer"] == "upper"
        if (f["name"],f["offset"],f["type"],f["access"],f.get("allowed_values")) != (r["upper"],r["offset"],"u16","request" if writable else "read",[1] if writable else None):
            raise ValueError("upper field mismatch: "+r["symbol"])
    if registers["groups"]["demo"] != [r["upper"] for r in rows]:
        raise ValueError("snapshot group mismatch")

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("roots",type=Path,nargs=3)
    check(*cli.parse_args().roots)
    print("PASS three-package bindings")
