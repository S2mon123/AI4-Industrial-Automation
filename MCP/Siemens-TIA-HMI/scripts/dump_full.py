import argparse
import json
from pathlib import Path
from screen_xml import read_screen

parser = argparse.ArgumentParser(description="Write HMI screen attributes and object XML to a JSON file.")
parser.add_argument("output", type=Path)
parser.add_argument("screens", nargs="+")
args = parser.parse_args()
payload = []
for path in args.screens:
    screen, objects = read_screen(path)
    payload.append({"source": Path(path).name, "screen": screen, "objects": objects})
with args.output.open("x", encoding="utf-8") as output:
    json.dump(payload, output, ensure_ascii=False, indent=2)
