"""Relocatable launcher for source bundles and installed local environments."""

import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
local_python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if local_python.is_file() and Path(sys.executable).resolve() != local_python.resolve():
    os.execv(str(local_python), [str(local_python), str(Path(__file__).resolve()), *sys.argv[1:]])
sys.path.insert(0, str(root / "src"))
if (root / "config.local.json").is_file():
    os.environ.setdefault("PFBRIDGE_CONFIG", str(root / "config.local.json"))
if len(sys.argv) > 1 and sys.argv[1] == "mcp":
    from powerfactory_bridge.mcp_server import main

    main(sys.argv[2:])
else:
    from powerfactory_bridge.cli import main

    raise SystemExit(main(sys.argv[1:]))
