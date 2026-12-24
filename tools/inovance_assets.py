"""Check exact worker bytes. --update canonicalizes JSON/lock during development only."""

import argparse
import importlib.util
from pathlib import Path
import json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true")
    parser.add_argument(
        "--module",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "MCP/Inovance-AutoShop-PLC",
    )
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location(
        "worker_assets", args.module / "src/worker_assets.py"
    )
    asset = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(asset)
    checked = (asset.update if args.update else asset.verify)(args.module / "native")
    print(
        json.dumps({"status": "PASS_ASSET_INTEGRITY_ONLY", "sha256": checked}, indent=2)
    )


if __name__ == "__main__":
    main()
