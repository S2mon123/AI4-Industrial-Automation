"""Black-box acceptance against a single extracted module, without a controller."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from threading import Thread
from time import monotonic


@contextmanager
def client(entry, cwd, version, extra, args=()):
    clean = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith("SIEMENS_") and k.lower() != "tiaportallocation"
    }
    start = monotonic()
    cmd = (
        [str(entry), *args]
        if entry.suffix == ".exe"
        else [sys.executable, str(entry), *args]
    )
    with subprocess.Popen(
        cmd,
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**clean, **extra},
    ) as child:
        lines = Queue()
        errors = []
        reader = Thread(
            target=lambda: [lines.put(line) for line in child.stdout], daemon=True
        )
        log = Thread(target=lambda: errors.append(child.stderr.read()), daemon=True)
        reader.start()
        log.start()
        counter = 0

        def send(method, params, reply=True):
            nonlocal counter
            counter += 1
            request = dict(jsonrpc="2.0", method=method, params=params)
            if reply:
                request["id"] = counter
            child.stdin.write(json.dumps(request).encode() + b"\n")
            child.stdin.flush()
            if reply:
                response = json.loads(lines.get(timeout=15))
                assert (
                    response["jsonrpc"] == "2.0"
                    and response["id"] == counter
                    and "result" in response
                ), response
                return response["result"]

        def call(name, **kwargs):
            reply = send("tools/call", dict(name=name, arguments=kwargs))
            if name.endswith("health") and "structuredContent" not in reply:
                reply["structuredContent"] = json.loads(reply["content"][0]["text"])
            return reply

        try:
            protocol = "2025-06-18"
            init = send(
                "initialize",
                dict(
                    protocolVersion=protocol,
                    capabilities={},
                    clientInfo={"name": "accept", "version": "1"},
                ),
            )
            assert init["protocolVersion"] == protocol and init["serverInfo"][
                "version"
            ].startswith(version), init
            send("notifications/initialized", {}, False)
            listed = send("tools/list", {})["tools"]
            elapsed = monotonic() - start
            assert elapsed < 5, elapsed
            names = {t["name"] for t in listed}
            assert listed and len(names) == len(listed)
            yield names, call, listed
            end = monotonic()
            child.stdin.close()
            assert child.wait(timeout=5) == 0
            reader.join(1)
            assert not reader.is_alive() and lines.empty()
            print(
                entry.name,
                len(names),
                "tools, list %.2fs, EOF %.2fs" % (elapsed, monotonic() - end),
                flush=True,
            )
        except BaseException:
            if child.poll() is None:
                child.kill()
            log.join(1)
            if errors:
                print(errors[0].decode(errors="replace")[-1400:], file=sys.stderr)
            raise


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="独立 MCP ") as t:
        base = Path(t)
        module = shutil.copytree(
            source,
            base / "汇川 module",
            ignore=shutil.ignore_patterns("__pycache__", "reports", ".venv"),
        )
        with client(
            module / "start_mcp.py",
            base,
            "0.12.0",
            {"AUTOSHOP_MCP_WORKSPACE": str(module / "examples")},
        ) as (names, call, listed):
            assert len(names) == 31
            assert "autoshop_compile_h5u_native" in names
            assert not call("autoshop_health")["structuredContent"]["device_write"]
            src = dict(file="base.csv", encoding="utf-8")
            assert (
                call("autoshop_check_bindings", source=src, contract="hmi.json")[
                    "structuredContent"
                ]["status"]
                == "PASS"
            )
            assert (
                call(
                    "autoshop_generate_report",
                    job=dict(candidate=src, contract="hmi.json"),
                )["structuredContent"]["status"]
                == "PASS"
            )
            assert (
                call("autoshop_normalize_export", source=dict(file="../bad.csv"))[
                    "structuredContent"
                ]["status"]
                == "ERROR"
            )

            def invoke(tool, **kwargs):
                return call("autoshop_" + tool, **kwargs)["structuredContent"]

            pair = dict(baseline=src, candidate=dict(file="next.csv"))
            assert len(invoke("compare_snapshots", **pair)["changes"]) == 2
            assert invoke("prepare_offline_patch", **pair)["status"] == "MANUAL_REVIEW"
            assert (
                invoke("verify_native_evidence", file="base.csv", sha256="0" * 64)[
                    "integrity"
                ]
                == "MISMATCH"
            )
            assert (
                invoke("batch_review", jobs=[dict(candidate=src, contract="hmi.json")])[
                    "results"
                ][0]["status"]
                == "PASS"
            )
            assert (
                invoke(
                    "validate_logic_plan",
                    delay_ms=1,
                    ticks=[dict(enabled=True, elapsed_ms=1, expected=True)],
                )["status"]
                == "PASS"
            )
            assert (
                invoke(
                    "replay",
                    frames=[
                        dict(
                            sequence=1,
                            age_ms=1,
                            connected=True,
                            quality="good",
                            value=True,
                        )
                    ],
                )["trace"][0]["state"]
                == "accepted"
            )
    print("PASS")
