"""Start the locally built TIA Openness bridge over MCP stdio."""

import json
import os
from pathlib import Path
import subprocess
import sys


root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
installed = local_app_data / "SiemensTiaPlugins" / manifest["name"] / manifest["version"]
checkout = root / "runtime" / "TiaHmiMcp.exe"
bridge = next((item for item in (checkout, installed / "TiaHmiMcp.exe") if item.is_file()), None)
if bridge is None:
    sys.exit("Run the local build command in this plugin's README before loading its MCP server.")
sys.exit(subprocess.call([str(bridge), *sys.argv[1:]], cwd=root))
