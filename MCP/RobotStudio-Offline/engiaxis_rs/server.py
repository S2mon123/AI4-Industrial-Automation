"""CLI entry and compatibility exports."""

import argparse
import json
import sys
from pathlib import Path

from .contracts import check
from .service import dispatch, failure
from .stdio import serve


def main() -> None:
    getattr(sys.stdout, "reconfigure")(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--call")
    parser.add_argument("--args", default="{}")
    parser.add_argument("--args-file", type=Path)
    parser.add_argument("--request-id")
    options = parser.parse_args()
    if not options.call:
        serve()
        return
    try:
        arguments = json.loads(
            options.args_file.read_text(encoding="utf-8-sig") if options.args_file else options.args
        )
        value = dispatch(options.call, arguments, options.request_id)
    except (OSError, ValueError) as error:
        value = failure(
            options.call, options.request_id or "unsubmitted", "INVALID_ARGUMENT_FILE", str(error)
        )
    print(json.dumps(value, ensure_ascii=False))
    raise SystemExit(0 if value["ok"] else 1)


__all__ = ["check", "dispatch", "main"]
