"""Write a documented internal TONR or software pulse counter in an isolated native project."""

import shutil

from . import core as c
from .migration import directory, dump, write
from .native_compile import (
    clear_generated,
    toolchain,
    validated_build,
    worker_call,
    worker_path,
)


def build(folder, kind):
    validated_build(folder)
    token, out = directory()
    p = out / "H5U"
    shutil.copytree(c.safe(folder + "/H5U"), p)
    if kind == "timer":
        name = "ManualTONR"
        il = "LD M0\nTONR K100 M1 M2 D10\n"
    else:
        name = "ManualPulseCount"
        il = "LDP M0\nINC D20\nLD M1\nMOV K0 D20\n"
    root, profile = toolchain()

    def call(action, **kw):
        ready, r, e, stderr = worker_call(
            worker_path(), root, action, dict(projectPath=str(p), **kw), timeout=180
        )
        return dict(ready=ready, response=r, exit=e, stderr=stderr)

    r = dict(
        directory=token,
        kind=kind,
        name=name,
        requested_il=il,
        manual="H5U and Easy Instruction Guide EN: TONR pp905-906; INC p183",
        write=call("write_ladder_il", pouName=name, pouKind="SBR", il=il),
    )
    if r["write"]["response"].get("ok"):
        clear_generated(p)
        r["compile"] = call("compile_project")
        r["reopen"] = call("read_pou", pouName=name)
        r["status"] = (
            "NATIVE_COMPILED"
            if r["compile"]["response"].get("ok")
            and r["compile"]["exit"] == 0
            and r["compile"]["response"].get("compileCompleted") is True
            and all(
                (p / name).is_file() and (p / name).stat().st_size > 0
                for name in ("Output.prg", "userprog.prg")
            )
            and r["compile"]["response"].get("errorCount") == 0
            and r["reopen"]["response"].get("ok")
            else "NATIVE_REJECTED"
        )
    else:
        r["status"] = "CONVERSION_REJECTED"
    r["limits"] = [
        "isolated subprogram compilation; not physical runtime simulation",
        "not a dedicated CTU/CNT counter block",
    ]
    write(out / "manual-instruction.json", dump(r))
    return r
