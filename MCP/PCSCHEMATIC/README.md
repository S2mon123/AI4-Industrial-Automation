# PCSCHEMATIC Automation V17 MCP/CLI —0.6.6 candidate

An isolated native Windows connector with46 common MCP/CLI tools. Tested baseline:
Automation17.0.2.56 x86, adjacent typelib2.6, Python3.12x64.
[中文安装说明](README.zh-CN.md) · [Public acceptance and limits](docs/PUBLIC_ACCEPTANCE-0.6.6.md).

Use actual installed V17 resources/catalog records to author editable native PROs,
declare and verify paths/isolation, save/reopen, and export original PDF/lists/
formula reports. Includes native monostable5/2 composition, associated mechanical
catalog envelopes, protected device grouping and native report design quantities.
Purchase quantities and field/cabinet safety are separate, unverified conditions.

## Source installation

The complete module directory is the installation unit. requirements.txt has exact
pins for the repository/managed installer. requirements.lock retains strict hashes.
Large dependency wheels are not committed. Install to a new private environment:

```powershell
.\scripts\Install.ps1 -Python '<Python3.12-x64 python.exe>'
```

The script installs with the hash lock, preserves partial failures, and changes no
global Python or PATH. For offline use prepare an external cache with
scripts/Prepare-Wheelhouse.ps1, then pass -Wheelhouse <cache> -Offline to Install.ps1.
Managed hosts may use pip install -r requirements.txt in their isolated3.12runtime.

Prepare an owned V17 installation copy using scripts/prepare_private_installation.py,
then scripts/Configure.ps1 with explicit absolute executable/workspace paths.
Read-only is the default. Authoring requires a new isolated workspace, native launch
and explicitly authorized AllowWrite. The catalog entry is scripts/mcp_entry.py;
it uses explicit configuration, PCSCHEMATIC_CONFIG or module-private local.json.
CLI uses cli.py --config <absolute-config> <operation> --args-file <JSON>.
MCP envelopes are {arguments:{...}}. No shared host configuration is written.

Run scripts/verify_package.py and scripts/check_integration.py, then
scripts/reproduce_completion.py --config <absolute-config> for a from-blank
public-CLI feature sample. Missing real teaching records produce an explicit
partial result. Inspect every nested state; transport success is not native success.
Uninstall.ps1 removes only this module's private environment, preserving projects.

The report module under native-module/prebuilt is original project code, not a
vendor binary. Source/build hashes, fixed nonce/PID/document contract, reproducible
build recipe and Free Pascal runtime notices accompany it. V17 ExecuteModule runs
fixed report updates only; no arbitrary DLL/script, MIF/menu installation, COM
registration or vendor patch. See native-module/README.md.

Native CAD paths are not fluid simulation. Envelopes are not certified enclosure
mounting/thermal/clearance design. Actual selection, procurement, remote libraries,
arbitrary PLC macros and field commissioning need separate evidence. Formal Suite
source/profile registration is maintainer work; this source candidate is not a
claim of current market activation. Drawing lessons await user visual approval.
