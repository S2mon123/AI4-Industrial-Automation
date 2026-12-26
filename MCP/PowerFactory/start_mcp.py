"""EngiAxis python-script entry point for the independent PowerFactory module."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from powerfactory_bridge.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
