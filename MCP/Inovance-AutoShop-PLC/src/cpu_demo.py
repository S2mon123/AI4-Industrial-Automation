"""Version-pinned CPU catalog and internal ladder smoke builds. No device communication."""

import json
import re
from pathlib import Path

from . import core as c
from .migration import directory, dump, write
from .native_compile import clear_generated, toolchain, worker_call, worker_path

MODELS = {"H5U", "H3U", "H3U-XA", "H2U-XP", "H1U-XP"}
MODULE = Path(__file__).resolve().parents[1]


def model_guard(model, root):
    c.need(model in MODELS, "CPU_NOT_IN_TEST_SCOPE")
    profile = json.loads(
        (MODULE / "native/profiles/cpu-extensions-4.12.0.0.json").read_bytes()
    )
    item = profile["models"][model]
    for rel, sha in item["files"].items():
        p = root / rel
        c.need(
            p.is_file() and c.digest(p.read_bytes()) == sha, "CPU_TOOLCHAIN_MISMATCH"
        )
    return item


def catalog():
    root, profile = toolchain()
    ready, r, e, stderr = worker_call(worker_path(), root, "list_models", {})
    c.need(r.get("ok") and e == 0, "CPU_CATALOG_FAILED")
    result = []
    for row in r.get("models", []):
        result.append(
            dict(
                series=row.get("series"),
                model=row.get("model"),
                gcm_modal=row.get("gcmModal"),
                hardware_file=row.get("hardwareFile"),
                architecture=row.get("architecture"),
                vendor_catalog_claim=dict(st_and_fb=row.get("supportsStAndFb")),
                status="CATALOG_ONLY_NOT_NATIVE_SUPPORT",
            )
        )
    return dict(
        status="LOCAL_VENDOR_CATALOG",
        version=ready.get("autoShopVersion"),
        count=len(result),
        models=result,
        disclaimer="Catalog recognition is not compile/write compatibility. See tested matrix.",
    )


def ladder_il(model, networks):
    c.need(model in MODELS, "CPU_NOT_IN_TEST_SCOPE")
    c.need(isinstance(networks, list) and 1 <= len(networks) <= 16, "NETWORK_COUNT")
    lines, coils = [], set()
    for network in networks:
        c.need(
            isinstance(network, dict)
            and set(network) == {"any_of", "all_of", "none_of", "coil"},
            "NETWORK_FIELDS",
        )
        for key, minimum, maximum in (
            ("any_of", 1, 4),
            ("all_of", 0, 8),
            ("none_of", 0, 8),
        ):
            c.need(
                isinstance(network[key], list)
                and minimum <= len(network[key]) <= maximum,
                "CONTACT_COUNT",
            )
        operands = (
            network["any_of"]
            + network["all_of"]
            + network["none_of"]
            + [network["coil"]]
        )
        c.need(
            all(
                isinstance(x, str) and re.fullmatch(r"M(?:0|[1-9][0-9]{0,2})", x)
                for x in operands
            ),
            "INTERNAL_M0_M999_REQUIRED",
        )
        c.need(network["coil"] not in coils, "DUPLICATE_COIL")
        coils.add(network["coil"])
        lines.append("LD " + network["any_of"][0])
        lines.extend("OR " + x for x in network["any_of"][1:])
        lines.extend("AND " + x for x in network["all_of"])
        lines.extend(
            ("ANDI " if model == "H5U" else "ANI ") + x for x in network["none_of"]
        )
        lines.append("OUT " + network["coil"])
    return "\n".join(lines) + "\n"


def demo(model, fault="none", networks=None):
    c.need(model in MODELS, "CPU_NOT_IN_TEST_SCOPE")
    c.need(fault in ("none", "invalid_operand"), "INVALID_FAULT")
    il = ladder_il(
        model,
        networks
        if networks is not None
        else [dict(any_of=["M0", "M1"], all_of=[], none_of=["M2"], coil="M10")],
    )
    root, profile = toolchain()
    guard = model_guard(model, root)
    token, out = directory()
    project = out / "InternalLadder"
    records = []

    def call(action, **kw):
        ready, r, e, stderr = worker_call(
            worker_path(),
            root,
            action,
            dict(projectPath=str(project), **kw),
            timeout=180,
        )
        records.append(
            dict(action=action, ready=ready, response=r, exit=e, stderr=stderr)
        )
        write(out / ("step-%02d.json" % len(records)), dump(records[-1]))
        return r, e

    created, e = call(
        "create_project",
        model=model,
        description="Synthetic internal ladder compatibility proof",
    )
    c.need(created.get("ok") and e == 0, "CPU_CREATE_REJECTED")
    # All operands are internal soft elements. No X/Y or physical endpoints.
    if fault == "invalid_operand":
        il = "LD M0\nOUT InvalidProofOperand\n"
    written, e = call("write_ladder_il", pouName="MAIN", pouKind="MAIN", il=il)
    if not written.get("ok") or e:
        result = dict(
            status="NATIVE_WRITE_REJECTED",
            native_compile=False,
            exit_code=1,
            model=model,
            directory=token,
            stage="write_ladder_il",
            fault=fault,
            error=written.get("error", "write failed"),
            vendor_diagnostic=True,
        )
        write(out / "result.json", dump(result))
        return result
    original_blocks = {p.name: c.digest(p.read_bytes()) for p in project.glob("*.LD")}
    clear_generated(project)
    initialized, e = call("compile_project")
    c.need(
        initialized.get("ok") is True
        and e == 0
        and initialized.get("compileCompleted") is True
        and initialized.get("errorCount") == 0,
        "CPU_INITIALIZE_REJECTED",
    )
    initial_read, e = call("inspect_project")
    initial_il = next(
        (
            p.get("il", "")
            for p in initial_read.get("pous", [])
            if p.get("name") == "MAIN"
        ),
        "",
    )
    expected = [" ".join(x.split()) for x in il.splitlines() if x.strip()]
    initial_actual = [
        " ".join(x.split())
        for x in initial_il.splitlines()
        if x.strip() and not x.strip().startswith("//")
    ]
    c.need(
        initial_read.get("ok") and e == 0 and expected == initial_actual,
        "CPU_INITIAL_READBACK_CHANGED",
    )
    before = {p.name: c.digest(p.read_bytes()) for p in project.glob("*.LD")}
    initialization = dict(
        original_blocks=original_blocks,
        normalized_blocks=before,
        logic_readback_matches=True,
        source_is_freshly_generated=True,
    )
    rounds = []
    for iteration in (1, 2):
        clear_generated(project)
        compiled, e = call("compile_project")
        current = {p.name: c.digest(p.read_bytes()) for p in project.glob("*.LD")}
        files = {
            p.name: dict(size=p.stat().st_size, sha256=c.digest(p.read_bytes()))
            for p in project.glob("*.prg")
            if p.stat().st_size > 0
        }
        coverage = {
            name: (project / "Compile" / (Path(name).stem + ".compile")).is_file()
            and (project / "Compile" / (Path(name).stem + ".compile")).stat().st_size
            > 0
            for name in before
        }
        success = (
            compiled.get("ok") is True
            and e == 0
            and compiled.get("compileCompleted") is True
            and compiled.get("errorCount") == 0
            and not compiled.get("interceptedDialogs")
            and not compiled.get("stPretreatDiagnostics")
            and "Output.prg" in files
            and current == before
            and all(coverage.values())
        )
        rounds.append(
            dict(
                iteration=iteration,
                ok=success,
                errors=compiled.get("errorCount"),
                architecture=compiled.get("architecture"),
                gcm_modal=compiled.get("gcmModal"),
                files=files,
                source_blocks_unchanged=current == before,
                block_intermediate_coverage=coverage,
            )
        )
        if not success:
            break
    opened, e = call("inspect_project")
    c.need(opened.get("ok") and e == 0, "CPU_REOPEN_REJECTED")
    main = next(
        (p.get("il", "") for p in opened.get("pous", []) if p.get("name") == "MAIN"), ""
    )
    expected = [" ".join(x.split()) for x in il.splitlines() if x.strip()]
    actual = [
        " ".join(x.split())
        for x in main.splitlines()
        if x.strip() and not x.strip().startswith("//")
    ]
    verified = expected == actual
    stable = len(rounds) == 2 and rounds[0]["files"].get("Output.prg", {}).get(
        "sha256"
    ) == rounds[1]["files"].get("Output.prg", {}).get("sha256")
    success = len(rounds) == 2 and all(r["ok"] for r in rounds) and stable and verified
    result = dict(
        status="CPU_DEMO_NATIVE_VERIFIED" if success else "CPU_DEMO_FAILED",
        native_compile=success,
        exit_code=0 if success else 1,
        network_count=sum(line.startswith("OUT ") for line in il.splitlines()),
        model=model,
        directory=token,
        project="InternalLadder",
        requested_il=il,
        readback_il=main,
        readback_matches=verified,
        rounds=rounds,
        output_stable=stable,
        source_blocks=before,
        initialization=initialization,
        toolchain_profile=profile["name"],
        hardware_profile=guard["hardware_file"],
        scope="Internal ladder only; no ST/FB/hardware/online scope inferred",
        runtime_verified=False,
    )
    write(out / "result.json", dump(result))
    return result
