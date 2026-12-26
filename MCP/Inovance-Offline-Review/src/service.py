"""CSV/binding review only. No engineering application, device or executable backend."""

import csv
import json
import os
from typing import Annotated, Literal
import uuid
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from . import core as c

VERSION = "0.1.0"
SERVER = Server("inovance-offline-review", version=VERSION)
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Empty(Model):
    pass


class Export(Model):
    file: Text
    peer: Text | None = None
    encoding: Literal["gb2312", "gbk", "utf-8"] = "utf-8"
    peer_encoding: Literal["", "gb2312", "gbk", "utf-8"] = ""
    cpu_model: Text = "unknown"
    project_id: Text = "unknown"
    tool_build: Text = "unknown"
    firmware_target: Text = "unknown"
    mapping: dict[Text, Text] | None = None

    def load(self):
        return c.snapshot(**{**self.model_dump(), "peer": self.peer or ""})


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


class Normalize(Model):
    source: Export
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=500)


class Compare(Model):
    baseline: Export
    candidate: Export
    allow_cpu_mismatch: bool = False


class BindingReview(Model):
    source: Export
    contract: Text


class Batch(Model):
    jobs: list[Job] = Field(min_length=1, max_length=10)


class Report(Model):
    job: Job


class ContractFile(Model):
    contract: Text


def review(job):
    snapshot = job.candidate.load()
    result = dict(
        kind="offline_export",
        sources=snapshot["sources"],
        points=len(snapshot["variables"]),
        issues=c.index(snapshot)[1],
    )
    if job.baseline:
        result["diff"] = c.diff(job.baseline.load(), snapshot)
    if job.contract:
        data = c.read(job.contract, [".json"])
        result.update(
            contract_sha256=c.digest(data),
            bindings=c.check(snapshot, Contract.model_validate_json(data).bindings),
        )
    result["status"] = (
        "FAIL"
        if result["issues"] or result.get("diff", {}).get("baseline_issues")
        else result.get("bindings", {}).get("status", "REVIEW")
    )
    return result


def health(args):
    try:
        c.safe("workspace-validation-only")
        code = "READY" if c.ROOT.is_dir() else "WORKSPACE_MISSING"
    except c.Problem as error:
        code = str(error)
    return dict(
        status=code,
        version=VERSION,
        demo=not bool(
            os.getenv("INOVANCE_OFFLINE_WORKSPACE")
            or os.getenv("AUTOSHOP_MCP_WORKSPACE")
        ),
        workspace_exists=c.ROOT.is_dir(),
        software_required=False,
        engineering_backend=False,
        device_write=False,
        native_tools=0,
        tool_count=7,
        scope="Offline exported CSV/TSV + declared binding contracts only",
    )


def normalize(args):
    s = args.source.load()
    s.update(
        total=len(s["variables"]),
        issues=c.index(s)[1],
        variables=s["variables"][args.offset : args.offset + args.limit],
    )
    return s


def compare(args):
    return c.diff(args.baseline.load(), args.candidate.load(), args.allow_cpu_mismatch)


def bindings(args):
    return review(Job(candidate=args.source, contract=args.contract))["bindings"]


def batch(args):
    rows = []
    for job in args.jobs:
        try:
            r = review(job)
            rows.append(
                dict(
                    status=r["status"],
                    points=r["points"],
                    changes=len(r.get("diff", {}).get("changes", [])),
                    sources=r["sources"],
                )
            )
        except (ValueError, TypeError, OSError, csv.Error, RecursionError):
            rows.append(dict(status="ERROR", code="INVALID_REVIEW_INPUT"))
    return dict(results=rows)


def report(args):
    result = review(args.job)
    parent = c.safe("reports")
    parent.mkdir(exist_ok=True)
    folder = "reports/" + uuid.uuid4().hex
    c.safe(folder).mkdir()
    data = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    md = (
        "# 汇川离线点表审阅\n\n结论 **"
        + result["status"]
        + "**。仅核对输入导出与声明，不是工程编译或运行证明。以下为输入数据。\n\n~~~json\n"
        + data.replace("~", r"\u007e")
        + "\n~~~\n"
    )
    hashes = {}
    for name, body in (("review.json", data), ("review.md", md)):
        raw = body.encode("utf-8")
        with c.safe(folder + "/" + name).open("xb") as output:
            output.write(raw)
        hashes[name] = c.digest(raw)
    return dict(status=result["status"], directory=folder, sha256=hashes)


def contract(args):
    data = c.read(args.contract, [".json"])
    model = Contract.model_validate_json(data)
    ids = [b.id for b in model.bindings]
    return dict(
        status="PASS" if len(ids) == len(set(ids)) else "FAIL",
        bindings=len(ids),
        duplicate_ids=sorted({x for x in ids if ids.count(x) > 1}),
        sha256=c.digest(data),
    )


ROUTES = {
    "inovance_offline_health": (
        Empty,
        health,
        "Check workspace readiness; no engineering software or device connection.",
    ),
    "inovance_normalize_export": (
        Normalize,
        normalize,
        "Normalize exported CSV/TSV or a same-batch pair; return a bounded page with row/hash provenance.",
    ),
    "inovance_compare_snapshots": (
        Compare,
        compare,
        "Compare exported point snapshots; report field changes, metadata and rename candidates for manual review.",
    ),
    "inovance_check_bindings": (
        BindingReview,
        bindings,
        "Check a declared InoTouchPad/HMI variable binding contract against exported points; preserve unknown mapping information.",
    ),
    "inovance_batch_review": (
        Batch,
        batch,
        "Review at most ten independent exported point-table jobs without stopping other jobs on one bad input.",
    ),
    "inovance_generate_report": (
        Report,
        report,
        "Recompute a review and create NEW JSON/Markdown report files inside the workspace; never overwrite source exports.",
    ),
    "inovance_validate_contract": (
        ContractFile,
        contract,
        "Validate a local binding-contract JSON and duplicate IDs; this does not prove native HMI controls or addresses.",
    ),
}


def tool_list():
    return [
        types.Tool(
            name=name,
            description=description,
            inputSchema=model.model_json_schema(),
            annotations=types.ToolAnnotations(
                readOnlyHint=name != "inovance_generate_report",
                destructiveHint=False,
                openWorldHint=False,
            ),
        )
        for name, (model, fn, description) in ROUTES.items()
    ]


@SERVER.list_tools()
async def list_tools():
    return tool_list()


@SERVER.call_tool()
async def call_tool(name, arguments):
    if name not in ROUTES:
        result, failed = dict(status="ERROR", code="UNKNOWN_TOOL"), True
    else:
        model, fn, _ = ROUTES[name]
        try:
            result = fn(model.model_validate(arguments))
            failed = result.get("status") == "FAIL"
        except c.Problem as error:
            result, failed = dict(status="ERROR", code=str(error)), True
        except ValidationError as error:
            result, failed = (
                dict(
                    status="ERROR",
                    code="INVALID_ARGUMENTS",
                    fields=[list(x["loc"]) for x in error.errors()],
                ),
                True,
            )
        except UnicodeError:
            result, failed = dict(status="ERROR", code="ENCODING_ERROR"), True
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            csv.Error,
            OverflowError,
            RecursionError,
        ):
            result, failed = dict(status="ERROR", code="INVALID_INPUT_OR_IO"), True
    return types.CallToolResult(
        isError=failed,
        structuredContent=result,
        content=[
            types.TextContent(
                type="text",
                text=json.dumps(result, ensure_ascii=False, allow_nan=False),
            )
        ],
    )


async def main():
    async with stdio_server() as streams:
        await SERVER.run(*streams, SERVER.create_initialization_options())
