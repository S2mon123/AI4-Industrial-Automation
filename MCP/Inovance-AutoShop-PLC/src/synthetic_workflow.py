"""Synthetic H5U native workflow, independent of customer projects or external CLI."""

from . import core as c
from .migration import directory, dump, write
from .native_compile import clear_generated, toolchain, worker_call, worker_path


def run(fault="none"):
    root, profile = toolchain()
    worker = worker_path()
    token, out = directory()
    p = out / "OfflineProof"
    records = []

    def call(action, **kw):
        ready, r, e, stderr = worker_call(
            worker, root, action, dict(projectPath=str(p), **kw)
        )
        # Store complete evidence locally. Public tool output exposes relative paths and short status only.
        records.append(
            dict(action=action, ready=ready, response=r, exit=e, stderr=stderr)
        )
        write(
            out / ("step-%02d.json" % len(records)),
            dump(dict(records=records, synthetic=True, fault=fault)),
        )
        return r, e

    result, e = call(
        "create_project", model="H5U", description="Synthetic offline native proof"
    )
    c.need(result.get("ok") and e == 0, "SYNTHETIC_CREATE_FAILED")
    code = "IF M0 THEN D0 := 0; ELSIF M1 THEN D0 := D0 + 1; END_IF;"
    if fault == "missing_symbol":
        code += " MissingProof := TRUE;"
    result, e = call("upsert_st_pou", pouName="OfflineProof", pouKind="SBR", code=code)
    c.need(result.get("ok") and e == 0, "SYNTHETIC_ST_FAILED")
    result, e = call(
        "write_ladder_il",
        pouName="MAIN",
        pouKind="MAIN",
        il="LD M8000\nCALL OfflineProof\n",
    )
    c.need(result.get("ok") and e == 0, "SYNTHETIC_LD_FAILED")
    clear_generated(p)
    compiled, e = call("compile_project")
    success = (
        compiled.get("ok") is True
        and e == 0
        and compiled.get("compileCompleted") is True
        and compiled.get("errorCount") == 0
        and not compiled.get("interceptedDialogs")
        and all(
            (p / n).is_file() and (p / n).stat().st_size > 0
            for n in ("Output.prg", "userprog.prg")
        )
    )
    opened, e = call("inspect_project")
    c.need(opened.get("ok") and e == 0, "SYNTHETIC_REOPEN_FAILED")
    body = next(
        (
            x.get("code", "")
            for x in opened.get("pous", [])
            if x.get("name") == "OfflineProof"
        ),
        "",
    )
    c.need(body.replace("\r\n", "\n").strip() == code.strip(), "SYNTHETIC_BODY_CHANGED")
    main = next(
        (x.get("il", "") for x in opened.get("pous", []) if x.get("name") == "MAIN"), ""
    )
    c.need("CALL" in main and "OfflineProof" in main, "SYNTHETIC_CALL_MISSING")
    diagnostics = [
        x for x in compiled.get("diagnostics", []) if x.get("Severity") == "error"
    ]
    result = dict(
        status="NATIVE_COMPILED" if success else "NATIVE_COMPILE_FAILED",
        directory=token,
        project="OfflineProof",
        native_compile=success,
        exit_code=0 if success else 1,
        error_count=compiled.get("errorCount"),
        worker_exit=records[-2]["exit"],
        readback_exact=True,
        main_call_verified=True,
        synthetic=True,
        fault=fault,
        diagnostics=diagnostics,
        artifacts={
            n: dict(size=(p / n).stat().st_size, sha256=c.digest((p / n).read_bytes()))
            for n in ("Output.prg", "userprog.prg")
            if (p / n).is_file()
        },
        source=code,
        runtime_verified=False,
    )
    write(out / "result.json", dump(result))
    return result
