"""Start the PLC diagnostics MCP with the local configured interpreter and profile."""
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent
local = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "SiemensTiaPlugins" / "upper-computer"
settings = local / "settings.json"
options = json.loads(settings.read_text(encoding="utf-8-sig")) if settings.is_file() else {}
venv_python = local / "mcp-venv" / "Scripts" / "python.exe"
configured_python = options.get("python")
python = os.environ.get("SIEMENS_UPPER_PYTHON") or (
    configured_python if configured_python and Path(configured_python).is_file()
    else str(venv_python) if venv_python.is_file()
    else sys.executable
)
profile = os.environ.get("SIEMENS_UPPER_PROFILE") or options.get("profile")
command = [python, "-u", str(root / "src" / "server.py")]
if profile:
    command.extend(["--profile", profile])
try:
    raise SystemExit(subprocess.call([*command, *sys.argv[1:]]))
except OSError as error:
    print(f"Cannot launch the upper-computer MCP: {error}. See scripts/setup.ps1.", file=sys.stderr)
    raise SystemExit(1)
