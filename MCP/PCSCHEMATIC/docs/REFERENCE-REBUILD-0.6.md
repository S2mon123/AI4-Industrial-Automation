# Native reference reconstruction, local 0.6.0 candidate

This unpublished candidate adds a bounded `native-reference-rebuild-1` workflow.
It rebuilds a hash-bound, user-provided native reference audit and associated
graphic records using PCSCHEMATIC V17 native objects. It is not a general EPLAN
backup importer, a vendor macro converter, or a construction approval tool.

Use `validate_reference(filename)` before `build_reference(filename, sha256,
source_hashes, job_id)`. MCP names have the usual `pcschematic_` prefix and an
`arguments` object. CLI operations call the identical shared service.

The specification binds `audit`, `graphics`, `design`, `vectors` and optional
`catalog` JSON inputs by exact filename and SHA256. Every selected stock SYM must
also be an unchanged copy of the explicit selected installation's native library.
The validator checks bounded data, function identities and resolved source ports.
Exact local catalog matches are queried again through the read-only database
snapshot and included among immutable job inputs. Source pin labels conflicting
with catalog PINDATA prevent article assignment for that device.

The native worker creates pages, source-grouped stock symbol representations,
explicit electrical connections and real signal symbols, native text and graphic
objects, and selected mechanical dimension envelopes. Shape adaptations occur
only in the new project's private loaded library, never the vendor source files.
Multiple source edges sharing one signal occurrence use one native signal and
one conductor; the source graph never implies an internal device short.

Mechanical dimension envelopes are created through native LibTypes/Lines with
`IsMechanical` and a verified source scale. They are source-bound editable
envelopes, not manufacturer mounting macros. Reserved areas remain reservations.

Save, close and reopen checks cover every placed source symbol and pin, actual
assigned catalog metadata, all source native text values, and mechanical type,
scale and pose. The capture explicitly distinguishes electrical coordinates from
non-electrical graphics reviewed in the manufacturer PDF. Fresh native component,
part, terminal and cable lists are retained and exported to JSON/CSV. Procurement
quantity fields remain unknown rather than inferred from representation counts.

On the acceptance host, IPCsLists2/CreateConnectionList and
IPCsSymbol2/IsMetaconnected are blocked by the vendor type-library environment.
The workflow therefore returns PARTIAL for full direct relationship verification;
neither source EPLAN verification nor a matching PCSCHEMATIC wire shape is a
substitute for an actual returned native relationship. No COM registration or
license mechanism is altered to hide this limitation.

`export_pdf` optionally accepts `compact: true`. The original complete native
FILESAVEAS PDF is preserved, and a second vector PDF deduplicates identical PDF
objects and losslessly compresses streams using the locked pypdf library. It
does not rasterize drawings or replace fonts. Both hashes and exact page counts
are reported. Pixel comparison of the acceptance sample verified unchanged
rendering; the original manufacturer bytes remain available for inspection.

Research probes, private reference drawings, vendor libraries/databases,
installation copies, case plans and runtime/evidence files are excluded from the
plugin package. User-reviewed drawing experience has not been added to Skill.
