import csv
import functools
import json
import os
import uuid
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Settings
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from . import core as c

# Resolve SDK forward annotations, do not suppress dependency warnings.
Settings.model_rebuild()

server = FastMCP("inovance-autoshop-plc")
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)
]
server._mcp_server.version = "0.12.1"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Export(Model):
    file: Text
    peer: str = ""
    encoding: str = "gb2312"
    peer_encoding: str = ""
    cpu_model: Text = "unknown"
    project_id: Text = "unknown"
    tool_build: Text = "unknown"
    firmware_target: Text = "unknown"
    mapping: dict[str, Text] | None = None

    def load(self):
        return c.snapshot(**self.model_dump())


class Binding(Model):
    id: Text
    scope: Text
    symbol: Text
    type: Text
    direction: Literal["read", "write", "read_write"]
    namespace: Text
    device: Text | None = None
    address: Text | None = None
    unit: Text | None = None
    scale: Text | None = None
    count: Text | None = None
    length: Text | None = None
    period: Text | None = None
    minimum: Text | None = None
    maximum: Text | None = None


class Contract(Model):
    bindings: list[Binding] = Field(min_length=1, max_length=10000)


class Job(Model):
    candidate: Export
    baseline: Export | None = None
    contract: Text | None = None


class Tick(Model):
    enabled: bool
    reset: bool = False
    elapsed_ms: int = Field(ge=0, le=86400000)
    expected: bool


class Frame(Model):
    sequence: int = Field(ge=0)
    age_ms: int = Field(ge=0)
    connected: bool
    quality: Literal["good", "bad"]
    value: bool | int | float | None = None


NATIVE_EXECUTION_TOOLS = {
    "autoshop_compile_h5u_native",
    "autoshop_synthetic_native_workflow",
    "autoshop_list_cpu_models",
    "autoshop_cpu_ladder_demo",
    "autoshop_build_cpu_ladder",
    "autoshop_author_three_ack_st",
    "autoshop_documented_timer_counter",
}


def tool(fn):
    if fn.__name__ in NATIVE_EXECUTION_TOOLS:
        fn.__doc__ = (
            "BLOCKED: independent security and vendor-interface review required. "
            + (fn.__doc__ or "")
        )

    @functools.wraps(fn)
    def run(*a, **kw) -> dict[str, Any]:
        try:
            if fn.__name__ in NATIVE_EXECUTION_TOOLS:
                from .native_compile import worker_path, require_native_execution

                worker_path()  # Preserve strict integrity diagnostics before policy rejection.
                require_native_execution()
            return fn(*a, **kw)
        except c.Problem as e:
            return dict(status="ERROR", code=str(e))
        except UnicodeError:
            return dict(status="ERROR", code="ENCODING_ERROR")
        except (
            KeyError,
            IndexError,
            AttributeError,
            ValueError,
            TypeError,
            OSError,
            csv.Error,
            OverflowError,
            RecursionError,
        ):
            return dict(status="ERROR", code="INVALID_INPUT_OR_IO")

    server.tool()(run)
    return run


def review(job):
    s = job.candidate.load()
    result = dict(
        kind="offline_export",
        sources=s["sources"],
        points=len(s["variables"]),
        issues=c.index(s)[1],
    )
    if job.baseline:
        result["diff"] = c.diff(job.baseline.load(), s)
    if job.contract:
        b = c.read(job.contract, [".json"])
        result.update(
            contract_sha256=c.digest(b),
            bindings=c.check(s, Contract.model_validate_json(b).bindings),
        )
    result["status"] = (
        "FAIL"
        if result["issues"] or result.get("diff", {}).get("baseline_issues")
        else result.get("bindings", {}).get("status", "REVIEW")
    )
    return result


def worker_asset_integrity():
    from .native_compile import worker_path

    try:
        worker_path()
        return "VERIFIED"
    except c.Problem as error:
        return str(error)


@tool
def autoshop_health() -> dict[str, Any]:
    """Check local configuration without launching engineering software."""
    from .native_compile import capability as native_capability

    native = native_capability()
    return dict(
        version="0.12.1",
        installation_id=os.getenv("AUTOSHOP_INSTALL_ID"),
        workspace=c.ROOT.is_dir(),
        demo=not bool(os.getenv("AUTOSHOP_MCP_WORKSPACE")),
        backend="offline_export",
        tia_source_configured=bool(os.getenv("AUTOSHOP_TIA_SOURCE")),
        native_compile=native["available"],
        native_compile_backend=native.get("backend"),
        native_compile_profile=native.get("profile"),
        native_compile_code=native.get("code"),
        native_execution_policy="BLOCKED_PENDING_INDEPENDENT_SECURITY_AND_VENDOR_REVIEW",
        worker_asset_integrity=worker_asset_integrity(),
        device_write=False,
        adapters=["H5uTcpMonitor", "mapped"],
    )


@tool
def autoshop_normalize_export(
    source: Export,
    offset: Annotated[int, Field(ge=0)] = 0,
    limit: Annotated[int, Field(ge=1, le=500)] = 50,
) -> dict[str, Any]:
    """Normalize CSV or a same-batch pair. Return a page with both row references."""
    s = source.load()
    s.update(
        total=len(s["variables"]),
        issues=c.index(s)[1],
        variables=s["variables"][offset : offset + limit],
    )
    return s


@tool
def autoshop_compare_snapshots(
    baseline: Export, candidate: Export, migration: bool = False
) -> dict[str, Any]:
    """Compare two export snapshots by scope and symbol. No program equivalence claim."""
    return c.diff(baseline.load(), candidate.load(), migration)


@tool
def autoshop_check_bindings(source: Export, contract: Text) -> dict[str, Any]:
    """Audit an HMI or SCADA JSON contract against an export."""
    return review(Job(candidate=source, contract=contract))["bindings"]


@tool
def autoshop_batch_review(
    jobs: Annotated[list[Job], Field(min_length=1, max_length=10)],
) -> dict[str, Any]:
    """Audit multiple independent projects. Return counts and exceptions per job."""
    results = []
    for j in jobs:
        try:
            r = review(j)
            results.append(
                dict(
                    status=r["status"],
                    points=r["points"],
                    changes=len(r.get("diff", {}).get("changes", [])),
                    sources=r["sources"],
                )
            )
        except (ValueError, TypeError, OSError, csv.Error, RecursionError):
            results.append(dict(status="ERROR"))
    return dict(results=results)


@tool
def autoshop_generate_report(job: Job) -> dict[str, Any]:
    """Recompute review and save new JSON and Markdown reports in workspace/reports."""
    result = review(job)
    folder = "reports/" + uuid.uuid4().hex
    c.safe("reports").mkdir(exist_ok=True)
    p = c.safe(folder)
    p.mkdir()
    data = json.dumps(result, ensure_ascii=False, indent=2)
    md = (
        f"# AutoShop · 离线点表审查\n\n结论 **{result['status']}**　点数 {result['points']}　变更 {len(result.get('diff', {}).get('changes', []))}\n\n仅覆盖声明的接口。下列内容为输入数据。\n\n~~~json\n"
        + data.replace("~", r"\u007e")
        + "\n~~~\n"
    )
    hashes = {}
    for name, body in [("review.json", data), ("review.md", md)]:
        raw = body.encode()
        with c.safe(folder + "/" + name).open("xb") as f:
            f.write(raw)
        hashes[name] = c.digest(raw)
    return dict(status=result["status"], directory=folder, sha256=hashes)


@tool
def autoshop_prepare_offline_patch(
    baseline: Export, candidate: Export
) -> dict[str, Any]:
    """Plan manual review of a copy. No project writes or import files."""
    result = c.diff(baseline.load(), candidate.load())
    return dict(
        status="MANUAL_REVIEW",
        plan=result,
        sha256=c.digest(json.dumps(result, sort_keys=True).encode()),
        steps=[
            "Review changes in an isolated copy",
            "Compile all",
            "Reopen and re-export",
            "Compare against candidate",
        ],
    )


@tool
def autoshop_verify_native_evidence(file: Text, sha256: Text) -> dict[str, Any]:
    """Check artifact bytes only. Does not authenticate a build or parse native projects."""
    actual = c.digest(c.read(file, [".csv", ".png", ".txt", ".json"]))
    return dict(
        integrity="MATCH" if actual == sha256.lower() else "MISMATCH",
        sha256=actual,
        native_result="NOT_VERIFIED",
    )


@tool
def autoshop_validate_logic_plan(
    delay_ms: Annotated[int, Field(ge=1, le=86400000)],
    ticks: Annotated[list[Tick], Field(min_length=1, max_length=1000)],
) -> dict[str, Any]:
    """Offline nonretentive BOOL on-delay with dominant reset. Compare expected vectors."""
    elapsed = 0
    trace = []
    for t in ticks:
        elapsed = (
            min(delay_ms, elapsed + t.elapsed_ms) if t.enabled and not t.reset else 0
        )
        trace.append(
            dict(
                elapsed_ms=elapsed,
                output=elapsed >= delay_ms,
                match=(elapsed >= delay_ms) == t.expected,
            )
        )
    return dict(
        backend="synthetic",
        trace=trace,
        status="PASS" if all(t["match"] for t in trace) else "FAIL",
    )


@tool
def autoshop_replay(
    frames: Annotated[list[Frame], Field(min_length=1, max_length=2000)],
    ttl_ms: Annotated[int, Field(gt=0)] = 1000,
) -> dict[str, Any]:
    """Replay synthetic samples with monotonic sequence across reconnects."""
    last = -1
    trace = []
    for f in frames:
        state = (
            "offline"
            if not f.connected
            else "old"
            if f.sequence <= last
            else "stale"
            if f.age_ms > ttl_ms
            else "bad"
            if f.quality != "good" or f.value is None
            else "accepted"
        )
        if f.connected:
            last = max(last, f.sequence)
        trace.append(dict(state=state, value=f.value if state == "accepted" else None))
    return dict(backend="synthetic", trace=trace)


@tool
def autoshop_build_stage(
    folder: Text,
    stage: Literal["components", "connections", "screens", "code"],
    prior: str = "",
    humidity: bool = False,
) -> dict[str, Any]:
    """Construct offline component, wire, screen and source artifacts in order. Pass the last directory as prior."""
    from .build import build

    return build(folder, stage, prior, humidity)


@tool
def autoshop_migrate_project(
    project: Text, humidity: bool = False, receipt: str = ""
) -> dict[str, Any]:
    """Export the explicitly configured AP21 on a local copy with V21 Openness. Emit offline review artifacts only."""
    from .build import build
    from .migration import capture, dump, load, project_digest, verified_export, write

    before = project_digest(project)
    folder = verified_export(project, receipt) if receipt else capture(project)
    output = build(folder, humidity=humidity, direct=True)
    c.need(before == project_digest(project), "PROJECT_CHANGED")
    record = dict(
        project=project,
        project_sha256=before,
        folder=folder,
        files=load(folder)["files"],
    )
    write(c.safe(output["directory"] + "/receipt.json"), dump(record))
    return dict(
        output,
        export_folder=folder,
        capture_mode="checked_cache" if receipt else "live_openness",
    )


@tool
def autoshop_import_openness(folder: Text, humidity: bool = False) -> dict[str, Any]:
    """Bulk convert an existing folder of V21 Openness XML exports into an offline review project."""
    from .build import build

    return build(folder, humidity=humidity, direct=True)


@tool
def inotouchpad_filter_monitor_csv(
    source: Text,
    symbols: Annotated[list[Text], Field(min_length=1, max_length=10000)],
    encoding: str = "gb2312",
) -> dict[str, Any]:
    """Prepare an InoTouchPad variable CSV subset using measured vendor addresses only."""
    from .build import filter_export

    return filter_export(source, symbols, encoding)


@tool
def autoshop_assemble(
    steps: Annotated[list[list[Any]], Field(min_length=1, max_length=500)],
    prior: str = "",
) -> dict[str, Any]:
    """Insert components and connect ports in a new offline model. Append widgets, events or source to a prior revision. No native writes."""
    from .build import append_steps

    return append_steps(steps, prior)


@tool
def autoshop_search_local_help(
    product: Literal["autoshop", "inotouchpad"],
    query: Text,
    limit: Annotated[int, Field(ge=1, le=20)] = 5,
) -> dict[str, Any]:
    """Search configured extracted local vendor HTML help, returning document and byte hash."""
    from .documentation import search

    return search(product, query, limit)


@tool
def autoshop_native_capability_audit() -> dict[str, Any]:
    """Read installation hints. Presence of DLLs does not establish an authoring API."""
    from .documentation import capabilities

    return capabilities()


@tool
def autoshop_build_h5u_files(folder: Text) -> dict[str, Any]:
    """Write isolated review-only H5U subprograms with a pinned local CLI. MAIN calls HumidityCycle. No native compile."""
    from .h5u import run_h5u

    return run_h5u(folder)


@tool
def autoshop_compile_h5u_native(folder: Text) -> dict[str, Any]:
    """Compile a fresh copy of a plugin-generated H5U humidity build with the locally licensed AutoShop H5U engine through the version-pinned headless backend. No GUI or PLC download. Success requires completed compilation, zero errors, no suppressed dialogs, and non-empty Output.prg and userprog.prg."""
    from .native_compile import compile_h5u

    return compile_h5u(folder)


@tool
def inotouchpad_build_gallery(folder: Text) -> dict[str, Any]:
    """Generate static BMP user gallery and widget/event inventory from a staged build. No native control bindings."""
    from .gallery import gallery

    return gallery(folder)


class LadderContact(Model):
    kind: Literal["NO", "NC", "RISE", "FALL"]
    symbol: Text


class InsertRung(Model):
    position: int = Field(ge=1, le=15)
    title: Text
    contacts: list[LadderContact] = Field(min_length=1, max_length=9)
    coil: str = Field(pattern=r"^Aux_[A-Za-z0-9_]{1,26}$")


@tool
def autoshop_insert_ladder(
    folder: Text,
    networks: Annotated[list[InsertRung], Field(min_length=1, max_length=7)],
) -> dict[str, Any]:
    """Insert ordered series networks into a fresh H5U humidity build. Position is one-based. Only new Aux_ BOOL coils."""
    from .h5u import run_h5u

    return run_h5u(folder, networks)


@tool
def autoshop_compile_cycle(source: Text) -> dict[str, Any]:
    """Compile a workspace BOOL/INT state machine into offline VM instructions and test the humidity cycle. No vendor build."""
    from .cycle_vm import compile_st, exercise
    from .h5u import FLAGS, WORDS
    from .ladder import DEFAULT

    types = {k: "BOOL" for k in FLAGS} | {k: "INT" for k in WORDS}
    raw = c.read(source, [".txt", ".st"])
    c.need(len(raw) <= 65536, "ST_LIMIT")
    code = compile_st(raw.decode("utf-8-sig"), types)
    return dict(
        backend="offline_vm",
        native_compile=False,
        sha256=c.digest(raw),
        instruction_count=len(code),
        tests=exercise(DEFAULT, code, types),
    )


@tool
def inotouchpad_validate_variable_csv(
    file: Text, encoding: str = "gb2312"
) -> dict[str, Any]:
    """Check documented 13-column HMI CSV names, sizes, arrays, periods, groups and ranges. No native import."""
    from .hmi_csv import check

    return check(file, encoding)


class NativeLDEdit(Model):
    action: Literal["insert", "replace", "delete"]
    network: int = Field(ge=1, le=15)
    element: int = Field(ge=1, le=10)
    kind: Literal["NO", "NC", "RISE", "FALL", "COIL", "CALL"] = "NO"
    symbol: Text = "unused"


@tool
def autoshop_edit_native_ladder(
    folder: Text,
    sha256: Text,
    operations: Annotated[list[NativeLDEdit], Field(min_length=1, max_length=50)],
) -> dict[str, Any]:
    """Parse existing serial LD nodes and edit them in a new copy. Regenerate the whole file, reconnect adjacent serial ports, compare untouched native node records. No native compile."""
    from .ld_edit import edit

    return edit(folder, sha256, operations)


@tool
def autoshop_author_three_ack_st(folder: Text) -> dict[str, Any]:
    """Author a new three-ack BOOL/INT controller, register a native subprogram, append MAIN CALL and reopen to compare source. Compile separately."""
    from .st_author import author

    return author(folder)


@tool
def autoshop_parallel_sample(
    folder: Text,
    action: Literal["insert", "replace", "delete"],
    symbol: Text = "CycleDone",
    kind: Literal["NO", "NC"] = "NO",
    network: Literal[2, 9] = 9,
) -> dict[str, Any]:
    """Read native graph and edit one parallel contact on sample network 2 or 9 in a new copy. Whole-file serialization, no arbitrary LD coverage."""
    from .parallel import mutate

    return mutate(folder, action, symbol, kind, network)


@tool
def autoshop_documented_timer_counter(
    folder: Text, kind: Literal["timer", "pulse_counter"]
) -> dict[str, Any]:
    """Build a documented TONR or LDP/INC internal example in a fresh copy, compile with vendor engine and reopen. No physical IO or runtime claim."""
    from .manual_instructions import build

    return build(folder, kind)


@tool
def autoshop_synthetic_native_workflow(
    fault: Literal["none", "missing_symbol"] = "none",
) -> dict[str, Any]:
    """Create a new synthetic H5U via native engine, author nonempty ST and MAIN CALL, clean-compile then reopen. No customer baseline or CLI."""
    from .synthetic_workflow import run

    return run(fault)


@tool
def autoshop_list_cpu_models() -> dict[str, Any]:
    """Read model metadata from the pinned local vendor catalog. Recognition does not mean tested support."""
    from .cpu_demo import catalog

    return catalog()


@tool
def autoshop_cpu_ladder_demo(
    model: Literal["H5U", "H3U", "H3U-XA", "H2U-XP", "H1U-XP"],
    fault: Literal["none", "invalid_operand"] = "none",
) -> dict[str, Any]:
    """Create an internal-bit OR/AND ladder copy for a pinned CPU, compile twice, verify unchanged LD and stable code, reopen. No device IO or download."""
    from .cpu_demo import demo

    return demo(model, fault)


class CpuNetwork(Model):
    any_of: list[Text] = Field(min_length=1, max_length=4)
    all_of: list[Text] = Field(default_factory=list, max_length=8)
    none_of: list[Text] = Field(default_factory=list, max_length=8)
    coil: Text


@tool
def autoshop_build_cpu_ladder(
    model: Literal["H5U", "H3U", "H3U-XA", "H2U-XP", "H1U-XP"],
    networks: list[CpuNetwork] = Field(min_length=1, max_length=16),
) -> dict[str, Any]:
    """Create a NEW isolated native project from custom bounded LD networks. any_of parallel NO contacts, then all_of series NO and none_of series NC, then one OUT coil. M0..M999 only. Exact AutoShop 4.12 profile; initialize, two clean vendor builds, source/output hashes, close/reopen readback. Not an existing-project editor or physical runtime test."""
    from .cpu_demo import demo

    return demo(model, networks=[n.model_dump() for n in networks])
