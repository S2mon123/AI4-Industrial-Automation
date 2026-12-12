"""Compatibility entry: use this interpreter and the same environment as src/server.py."""
from pathlib import Path
import runpy
import sys

src = Path(__file__).resolve().parent / "src"
sys.path.insert(0, str(src))
runpy.run_path(str(src / "server.py"), run_name="__main__")
