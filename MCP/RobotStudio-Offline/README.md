# RobotStudio Offline · 0.3.0

Independent EngiAxis IA module for Windows x64, Python 3.12 and ABB RobotStudio
2025.3 Build 25.3.11371.0 (.NET Framework 4.8). Install the complete directory.
`requirements.txt` is intentionally empty: runtime Python uses the standard library.

```powershell
python -m pip install -r <module>/requirements.txt
python -u <module>/start_mcp.py
```

Use absolute paths, one STDIO process per module, and any working directory.
Initialize MCP, send `notifications/initialized`, list tools, then call `rs_environment`.
Set `ROBOTSTUDIO_ROOT` to the local installation before installing the Add-In.
Health indicates technical availability; it does not establish license ownership or
commercial rights. See [Chinese instructions](README.zh-CN.md) and [notices](THIRD_PARTY_NOTICES.md).

`bridge.json` follows the Suite flat `prebuilt` filename/hash contract. Only owned
binaries are included. ABB software, models, backups, license files, keys, PDBs,
credentials and demo projects are excluded from source releases. Pack & Go is a
local export, never automatically distributed.

Workspace-owned local virtual controllers only. No network discovery or physical
controller operations. Acceptance scope: IRB6700-235/2.65 writing EngiAxis on RW6.16.0025.
Generic APIs do not imply every robot variant/CAD translator has been tested.
Per-tool evidence: `references/verification.json`. Historical and current evidence differ.

Customers use prebuilt assets. Maintainers use `scripts/build.ps1` with an authorized
local ABB environment. `tests/probe.py` checks MCP and offline planning without launching
ABB. Native acceptance is a separate explicit development procedure.
