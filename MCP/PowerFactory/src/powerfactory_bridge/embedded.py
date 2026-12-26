"""Read an existing application from a user-run native ComPython script."""

import json
from pathlib import Path

from .adapters.pf2024 import PF2024Adapter
from .config import Config
from .contracts import validate_call
from .errors import BridgeError, native_error

READ_TOOLS = {
    "pf_context",
    "pf_list_projects",
    "pf_list_study_cases",
    "pf_list_objects",
    "pf_list_types",
    "pf_get_attributes",
    "pf_topology",
    "pf_list_diagrams",
    "pf_project_folders",
}


def run_job(request_file, response_file, app):
    """Use an explicit native application supplied by a ComPython caller."""
    import powerfactory

    if not str(powerfactory.__version__).startswith("24.0."):
        raise BridgeError("VERSION_UNSUPPORTED", "Only the 24.0 adapter is implemented")
    if app is None:
        raise BridgeError("NOT_CONNECTED", "Run this entry from a native ComPython script")
    output = Path(response_file).resolve()
    calls = json.loads(Path(request_file).read_text(encoding="utf-8-sig"))
    if not isinstance(calls, list) or len(calls) > 100:
        raise BridgeError("INVALID_BATCH", "Embedded jobs must be arrays of at most 100 calls")
    adapter = PF2024Adapter(
        app, str(powerfactory.__version__), Config(artifact_root=str(output.parent)), embedded=True
    )
    results = []
    for entry in calls:
        try:
            name = entry["tool"]
            arguments = entry.get("arguments", {})
            validate_call(name, arguments)
            if name not in READ_TOOLS:
                raise BridgeError(
                    "EMBEDDED_TOOL_DENIED", "The embedded job interface exposes read tools only"
                )
            result = {"ok": True, "result": adapter.dispatch(name, arguments)}
        except BridgeError as exc:
            result = {"ok": False, "error": exc.as_dict()}
        except Exception as exc:
            result = {"ok": False, "error": native_error(exc).as_dict()}
        results.append(result)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {"mode": "embedded-read-tools", "results": results},
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    return results
