"""Negative controls for cross-package validation."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from check_demo_contract import check

cli=argparse.ArgumentParser()
cli.add_argument("roots",type=Path,nargs=3)
roots=cli.parse_args().roots
with tempfile.TemporaryDirectory() as tmp:
    copies=[Path(tmp)/str(i) for i in range(3)]
    for root,copy in zip(roots,copies):
        shutil.copytree(root/"examples",copy/"examples")
    check(*copies)
    for i,name,key in [(0,"v21-lad/offline-example.json","address"),(1,"demo-bindings.json","tag"),(2,"demo-registers.json","offset")]:
        path=copies[i]/"examples"/name
        original=path.read_text(encoding="utf-8")
        data=json.loads(original)
        record=(data["tags"] if i==0 else data if i==1 else data["fields"])[0]
        record[key]="MISMATCH"
        path.write_text(json.dumps(data),encoding="utf-8")
        try:
            check(*copies)
        except ValueError as e:
            print("PASS rejected",e)
        else:
            raise AssertionError(name)
        path.write_text(original,encoding="utf-8")
