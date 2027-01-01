"""Configure the isolated candidate. Output omits credentials."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engiaxis_rs.configure import prepare, write_private  # noqa: E402


def main():
    getattr(sys.stdout, "reconfigure")(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--robotstudio-root")
    parser.add_argument("--workspace")
    parser.add_argument("--runtime-workspace")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--output", type=Path, default=ROOT / "local-settings.json")
    parser.add_argument("--allow-offline-writes", action="store_true", default=None)
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    try:
        value = prepare(
            ROOT,
            args.output,
            args.robotstudio_root,
            args.workspace,
            args.runtime_workspace,
            args.port,
            False if args.read_only else args.allow_offline_writes,
        )
        if args.write:
            write_private(args.output, value)
        print(
            json.dumps(
                {
                    "ok": True,
                    "result": {k: v for k, v in value.items() if k != "token"},
                    "settings_path": str(args.output),
                    "written": args.write,
                },
                ensure_ascii=True,
            )
        )
    except (OSError, ValueError) as error:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": {
                        "code": getattr(error, "code", "CONFIGURATION_FAILED"),
                        "message": str(error),
                    },
                },
                ensure_ascii=True,
            )
        )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
