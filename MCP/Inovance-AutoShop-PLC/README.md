# Inovance AutoShop PLC 0.12.0 — offline trial

A single STDIO MCP service for Windows x64 / Python 3.12. Thirty-one tools, no PLC network or download functions. [中文使用说明](README.zh-CN.md).

New in 0.12: local vendor CPU catalog (recognition only), and bounded native internal ladder creation for H5U, H3U, H3U-XA, H2U-XP and H1U-XP. Both a repeatable demo and custom multi-network input are available. Native acceptance requires a fresh project, an explicitly recorded first initialization, two clean vendor compilations with frozen source blocks and stable nonempty output, per-block intermediate coverage, and inspection in a new worker process. This is compiler/readback evidence, not physical runtime verification.

H5U additionally has a synthetic authored-ST workflow and the earlier bounded offline LD editing tools. Their scope does not extend to the new CPU families. AutoShop must be exactly **4.12.0.0**, matching both checked-in vendor hash profiles. Other builds are refused. A8 and arbitrary external HCP migration are not verified.

## Install and run

Install the complete module directory in an isolated Python 3.12 x64 environment. `requirements.txt` is the fully pinned, hash-checked Windows CPython 3.12 dependency lock. No development SDK is needed to run the bundled MIT worker; native operations need the locally licensed AutoShop installation and .NET 8 **x86** runtime. No vendor DLLs/manuals or actual engineering projects are shipped.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt
.venv\Scripts\python.exe -u start_mcp.py
```

Set `AUTOSHOP_MCP_WORKSPACE` to a new absolute writable directory. Set `AUTOSHOP_ROOT` to the AutoShop installation root for native operations. Without AutoShop, initialization, tool discovery and CSV review still work; health reports the missing native prerequisite. No software is auto-installed or elevated. Configure argv as an array using absolute interpreter and script paths. Send initialize, initialized, tools/list, then tools/call. stdout is JSON-RPC only; logs go to stderr. Close stdin to exit.

Call `autoshop_health` first. `autoshop_build_cpu_ladder` accepts 1–16 networks; each has parallel NO `any_of`, series NO `all_of`, series NC `none_of`, and one `coil`. Only M0–M999 are accepted. Every call creates a fresh project; it does not edit arbitrary existing projects. `autoshop_list_cpu_models` does not grant support for the models it lists.

See [compatibility](docs/COMPATIBILITY.zh-CN.md), [verification](docs/VERIFICATION.zh-CN.md), [upstream provenance](docs/UPSTREAMS.md) and [notices](THIRD_PARTY_NOTICES.md). The version-pinned community worker calls undocumented local vendor interfaces; this is **not an official Inovance SDK**. HMI CSV/bitmap helpers are offline exchange/preview only, not InoTouchPad native authoring. Market/host publication is a separate acceptance step.
