> 历史版本记录：当前能力和候选验收请见 ACCEPTANCE-0.6.3.md。

# 0.5.0 local work candidate: native layout contracts

This candidate is unpublished and pending case review. Drawing-style experience
must not be added to the approved Skill until the user reviews the native case.
The existing read-only defaults, workspace authorization, source fingerprints,
owned native instance, immutable job inputs, and native topology checks apply.

## Native page headers and data

Plans can explicitly declare `page_data_definitions`, a list of unique field
names. Whitespace is significant in the V17 type library: `Drawing no.` and
`Drawing no. ` are distinct. Each page can declare `page_data`, mapping these
exact names to string values, and `page_header`, an explicit workspace `.sym`.

The header is included in the validated input hashes and immutable job
snapshots. The bridge defines the declared fields using
`IPCsDrawing.PageDataDefs`, assigns the indexed `IPCsPage.PageData`, and loads
the header through `IPCsPage.LoadPageHeader`. Reopened field values and the
presence of the native header are checked. Unknown missing fields can still
cause a vendor modal; the bridge does not automatically dismiss dialogs.

The separate V17 two-page probe verified header loading, drawing-number values,
save/reopen, and manufacturer PDF export. This is independent of complete-case
acceptance.

## Native PLC representations

The exact digest-bound local CPU1214C FILE macro has a bounded parser for
literal/state/repeat and bank/individual alternatives. Pin names and I/O
functions come from its matching PIN file. A physical device cannot mix a bank
representation with the alternative individual representations for that group.
Communication views remain unsupported. Selected electrical views do not imply
complete macro coverage or verified PLC program operation.

## Display-only name layout and signal approaches

Symbol specifications may supply `name_text` using explicit world coordinates,
height, rotation and native `origin` alignment (V17 enum 0-8), with the same
immutable-identity checks as display edits. Omitting alignment preserves the
library's original text anchor; an apparent coordinate offset alone therefore
does not guarantee label clearance.
`via_reference` may supply `from_via_mm` / `to_via_mm` for bent native signal
approaches, and `from_name_text` / `to_name_text` for name placement. These are
independent from read-only native signal reference text.

Geometry remains separate from electrical evidence. A Manhattan route,
non-overlapping lines, declared crossover, or matching object count cannot prove
electrical continuity. The existing reopened native terminal/cable relations and
same-net path verification are required.

Semantic builds also write CSV and JSON lists into their owned `lists/` folder,
using the fresh native lists from the same reopened document that supplied the
build's topology proof. The project SHA is checked again before writing these
exports. This does not use a caller-supplied cache. The existing standalone
`export_lists` tool still performs a separate fresh native read. Procurement
quantity verification remains unavailable and quantity cells stay empty.

## Scope of private reference material

User machine drawings, EPLAN examples, vendor binaries, component databases,
symbol libraries, private example projects, screenshots, runtime files and
research copies are excluded from the plugin candidate package. Case-specific
layout scripts are working aids, not a claimed generic automatic-routing tool.
