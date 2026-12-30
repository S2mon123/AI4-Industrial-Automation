# PCSCHEMATIC Automation V17 0.6.6 — public acceptance summary

This is a source-repository distribution of the measured0.6.6 Candidate-r3.
The frozen local offline archive SHA256 is
`364b31146f0b2b19a8771a6a1ff12750ffd991ea128295395631323a64409aa7`.
Original user projects, vendor resources, raw logs, screenshots, machine paths
and installation diagnosis are kept outside the repository.

## Distribution adaptation

The native feature core and original report DLL are preserved. Repository changes
are limited to the source distribution: requirements.txt contains exact pins for
the existing installer; requirements.lock retains hashes; large wheel caches and
standalone .codex-plugin metadata are excluded. The original DLL is relocated to
native-module/prebuilt with its identical source/build hashes and runtime notices.
The catalog starts scripts/mcp_entry.py and records the actual Python distribution
name. Source manifest, installer, README and packaging checks reflect this layout.
These files differ from the frozen archive; source fingerprints must not be
misrepresented as identical. Adapter/native retest results belong below.

## Measured feature baseline

PCSCHEMATIC Automation17.0.2.56 x86, original adjacent typelib2.6, Python3.12x64.

|Check|Result|Scope|
|---|---|---|
|Full regression|148 passed,1 skipped|The actual hardlink OS test was unavailable on the test volume, not counted as PASS.|
|MCP/CLI|PASS|46 common tools, real stdio handshake, passive health, strict arguments, UTF-8 under GBK, source-stale/read-only negative controls.|
|Native monostable5/2 diagram|PASS|Six actual native paths and two explicit isolation controls after save/reopen. Shipped native core/operators are composed only inside a new document libtype; five native supply/work/exhaust ports, no fake model or fluid solver.|
|Associated source pages|PASS|Append to a frozen copy, preserve earlier native identities/ports/geometry/text, bind existing device groups and a verified logical coil reference.|
|Native mechanical envelopes|PASS within scope|Three real catalog MECTYPE dimensions72×90,110×100,45×57.5mm, native object/type/scale/rotation/position readback. Teaching rails/reserve regions are excluded from hardware counts.|
|Native reports|PASS|Factory parts, PLC and terminal formula pages filled by actual V17 UpdateLists, saved/closed/reopened; not manually rendered tables. Repeat refresh retained12pages.|
|Native design quantities|PASS for selected articles|4025515150923,6940408100312,4011209274303 each displayed1. Parallel report columns and continuation pages are parsed independently. Purchase quantities stay unknown.|
|Clean reproduction|PASS|Independent complete public-CLI sample from a blank project; final display changes received targeted native path/layout/report/PDF retests in the verified clean environment.|
|PDF and display|PASS for feature sample|Original native4page PDF rendered; device labels and port numbers separated, subtitles below frame band, native short sheet titles. It is a feature sample, not a complete PLC workstation.|
|Uninstall/source protection|PASS|Only the private environment removed;74workspace files preserved; frozen candidates and original user case unchanged.|

The report helper is original project code using the documented V17 module ABI and
ExecuteModule entry. It admits fixed UpdateLists functions only, validates source/
binary hashes and nonce/PID/document, then the outer bridge checks actual filled
data after native reopen. It requires no COM registration or MIF/menu installation.
An independent rebuild was byte-identical. See native-module/README.md and notices.

## Reproduction

```powershell
.\scripts\Install.ps1 -Python <Python3.12-x64>
# Prepare a separate owned V17 copy, configure a new isolated workspace and
# explicitly authorize offline writes, as explained in README.zh-CN.md.
.\.venv\Scripts\python.exe scripts\reproduce_completion.py --config <absolute-config.json>
```

For air-gapped use first prepare a hash-verified cache in a separate directory with
scripts/Prepare-Wheelhouse.ps1, then Install.ps1 -Wheelhouse <cache> -Offline.
Managed source installation can install requirements.txt into its isolated3.12
environment. No global Python/PATH/registration or other project is modified.

## Limits and integration gate

Formal Suite software/source-profile registration and real host installation/
mount/start-stop/uninstall are **NOT RUN**, and current Suite does not include
this software ID. This source module and its manifest do not modify a packed
runtime or claim market publication. A reviewed source commit is required for the
maintainer's actual build; proposal metadata is explicitly labelled.

Actual valve/coil/terminal/enclosure/rail selection, mounting/thermal/clearance data,
field conditions and procurement rules require evidence. Native design counts do
not certify purchase/packaging/accessory counts. Fluid simulation, field safety,
PLC download, arbitrary full manufacturer FILE macros and remote libraries are not
claimed by the bounded local tests. Native PLC lists may include unused channels
from actual reference views; that does not prove all macro views are supported.

Drawing lessons still await user visual approval. Skill changes describe technical
contracts and measured boundaries only.

## Repository-layout verification

The actual repository variant passed149 automated tests with1 filesystem hardlink
skip. All41 exact dependency wheels were fetched from public PyPI under the
original SHA256 lock; the source installer then created its own environment using
that external verified cache. Large wheels are not committed.

The relocated original module was exercised through the public CLI against a
frozen native feature-project copy. Actual V17 UpdateLists, save/close/reopen and
three article design quantities each1 passed; report pages remained4 before/after
and source page properties were preserved. The DLL bytes/source hash did not
change. No registration was modified by this repository retest.

The repository's unmodified tools/bundle.py source checks passed for all five
modules. Exact final-tree bundle, protocol and privacy checks are recorded in the
contribution verification metadata; these do not replace formal Suite acceptance.
