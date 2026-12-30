# PCSCHEMATIC Automation V17 0.6.6

Measured baseline: Automation17.0.2.56 x86, selected local typelib2.6, Python3.12x64.
Only V17 native resources/interfaces are used. Workstation-specific diagnostics
and raw acceptance artifacts stay outside this distribution.

## Native feature improvements

* **Native formula report refresh:** `regenerate_reports` calls documented
  UpdateLists through the installed direct COM interface where available, or an
  original source-bound x86 module through V17 ExecuteModule. The module validates
  a nonce, PID and exact active document, performs fixed report functions only,
  then external code saves/reopens and checks actual filled data. Factory parts
  report regeneration with three real catalog models has passed. A loaded report
  header or returned module call alone cannot pass. Source/build/licensing and
  repeatable compilation are documented in `native-module/README.md`.
* **Native monostable5/2 composition:** `create_pneumatic_diagram` supports profile
  `v17-stock-monostable-52-v1` using exact shipped core, spring and electromagnet
  hashes. It deletes the two native pressure-pilot operators/ports only in a new
  document libtype, preserves the five-port core and copies native operator lines
  with styles/status. It has five true CAD conducting ports (supply1, working2/4,
  exhaust3/5), with independently read-back geometry after save/reopen. The small
  source-air/filter/valve/cylinder/separate-exhaust diagram passed six declared
  paths and two isolation controls. Valve state intent is documented, not native
  fluid simulation or a purchased model.
* **Associated mechanical pages:** optional source+SHA256 appends a page to a
  frozen copy. `bind_existing:true` requires a unique matching native component
  group, exact tag/article/type. New layout representations reuse that identity;
  duplicate/conflicting tags are not accepted as separate purchase quantities.
  Rectangular MECTYPE dimensions retain database-record/snapshot evidence.
  `autoplace` places envelopes into declared drawing-space rows with explicit gaps.
  Teaching envelopes and rails are layout aids excluded from hardware lists.
  They do not specify certified mounting, enclosure thermal design or field data.
* **Header prerequisites:** actual `.Field` / `.Fdata` custom bindings in selected
  native headers are read first. Only missing Project/Page/SymbolDataDefs names
  are appended with empty values, preserving original order/values. This prevents
  native missing-field interaction from stalling background authoring.
* **Native report quantities:** parts fields62/63/69 are read back as native
  type/article/design quantity on the same actual row. Optional `expected_quantities`
  compares exact native displayed values by article. These are design/report
  quantities; procurement/packaging/accessory quantities remain unknown.

## Plan contracts

There are46 public tools; MCP and CLI use the same strict core and immutable write
jobs. Each author/export request uses filename, sha256 and job_id. MCP envelopes
are `{arguments:{...}}`. Read `docs/TOOLS.json` and the technical Skill.

`pcs-pneumatic-diagram-1` has title, symbols, connections, isolated_pairs. Each
symbol selects the exact V17 installation-relative resource/hash, native position,
optional quadrant rotation/scale. Endpoints use symbol_id, exact native pin index
and expected_name. Orthogonal via_mm routes and explicit negative controls are
required. An assembly includes profile, spring/solenoid `{relative,sha256}` and
optional coil_tag. In append mode, coil_tag is verified against an existing native
2-pin device and stored as a logical actuator reference; this is not an invented
cross-domain electrical wire. No library port/model is guessed.

`pcs-mechanical-layout-1` has title and items. Catalog envelopes require article
and derive dimensions; teaching geometry requires dimensions_mm and provenance,
with no manufacturer article. Manual positions or autoplace are explicit. Optional
source/source_sha256 and per-item bind_existing preserve physical identity.
`autoplace` requires origin_mm,width_mm,item_gap_mm,row_gap_mm in drawing space;
its gaps are not manufacturer-required electrical/thermal installation clearances.

Both creation schemas may select a native page_header `{kind,relative,sha256}`.
Native page/source readback is mandatory; original source files remain unchanged.

`pcs-native-report-refresh-1` has source/source_sha256 and reports. A report has
kind, selected header/hash, required_values and optional parts-only
expected_quantities mapping article text to native quantity text. Report kinds:
parts/components/terminals/PLC/index/cables. Supported kinds are an API contract;
each requires its own actual filled-page acceptance. Missing kinds create selected factory headers; repeated calls update existing
native report headers without duplicating them. Expected values and native
quantities must still pass after save/reopen, even when an up-to-date page is
unchanged. Parallel table blocks and continuation pages are read independently.

## Boundaries and review

Original PRO is editable; original vendor PDF is viewing evidence. Native CAD
pneumatic paths do not establish pressure/flow/spool simulation or certified safety.
A generic5/2 teaching composition is not a selected real valve/coil. Actual cabinet,
rail profile, holes/clearances, component ratings, field conditions and purchase
rules still require real evidence. Remote/shared libraries and arbitrary PLC FILE
macros are not silently generalized from local tests.

Source and local test records preserve earlier frozen candidates and the original
six-page user case. Historical docs describe earlier versions; this document and
final package-bound external acceptance govern0.6.6. No upload, push or PR occurs
as part of packaging. Drawing lessons await the user's visual approval.

Formal Suite1.17.7 status does not yet include this software ID. Its public unified
runtime is a packed build; the standalone module does not modify it. Integration
metadata/proposal and source-review packaging can be reviewed in a PR; maintainer
source/profile registration and isolated formal-host acceptance remain separate.
A proposed registry shape is clearly marked as a proposal, not a supported vendor
runtime schema. No fabricated source commit, license bypass or installed-host
configuration modification is used.

## Reproduction

Run `scripts/reproduce_completion.py --config <absolute-local.json>` after locked
offline installation, private V17 setup and authorized offline writes. It creates
a new native coil identity, the monostable5/2 circuit, an associated catalog/teaching
layout, native parts report, fresh inventory and original PDF through public CLI
only. It does not use an old user project or an external graphic import.
A custom database missing teaching articles produces an explicit partial result.
The smaller prior scripts remain available for focused diagnosis.

## Package-bound native acceptance before freeze

* Existing six-page source preserved while adding the native5/2 page:6/6 paths,
  2/2 isolation controls, source objects/geometry/text and earlier pages passed;
  original Y1 group18 is a verified logical coil reference only.
* Associated layout preserves the prior seven pages and reuses G1group5,
  PLC1group13 and K1group17. Their two/seven/six native representations each count
  as one design instance. Teaching rail/reserve objects are excluded from lists.
  Fresh inventory has31 physical groups and4 actual PLC-address rows, no conflicts.
* Native parts, PLC and terminal report pages passed actual filled-value checks.
  Native article design quantities for4025515150923,6940408100312,4011209274303
  are each1. Repeat UpdateLists reused all headers and kept12 pages, with source
  snapshots/original page properties preserved. Parallel table/continuation-page
  parsing has positive/conflict regression tests. Procurement columns remain empty.
* The original Win32 report DLL was independently rebuilt byte-identically from
  included source, without executing a compiler installer or installing globally.

Final clean-package/native/PDF/ZIP records are maintained outside this source
archive. These scoped passes do not claim field safety or full manufacturer
catalog/remote-library coverage. Formal Suite registration remains maintainer work.

Native title blocks use an explicit `page_title` of at most50 characters when the
full title is longer. The full design title is retained. Default subtitles are
inside the header frame, and native port function roles remain metadata with
controlled visibility so they do not overlap explicit port numbers. This display
adjustment requires fresh save/reopen and native path checks in the final package.

Pneumatic symbols can declare `name_text_mm` to place their native device-name
label explicitly outside symbols/pipes. Actual native label coordinates, font,
height, orientation and unchanged FullName are verified after save/reopen.
Default explanatory text is below the factory header top band.
