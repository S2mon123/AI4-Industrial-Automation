# 0.3.1 candidate

- Added passive exact-build discovery, matching SDK checks, external private settings
  shared by CLI/worker/bootstrap, automatic loopback port and user-scoped ASCII cache.
- Defaulted native writes to explicit opt-in. Isolated 031 installation ownership;
  fixed UTF-8 configuration on Windows PowerShell 5 and verified failure rollback.
- Persisted mutation receipts across client restarts. Bound replies to request IDs
  and operations; malformed/late outcomes remain unknown and are never retried.
- Added explicit client disconnect, owned-run stop confirmation and revalidation on
  reconnect; unconfirmed stops prevent scene edits/new execution.
- Corrected actual MoveJ/MoveL updates with native readback, included instruction,
  enabled-argument and frame/robot/load identity in validation fingerprints, and
  removed name-based geometry exclusions. Restricted unsupported frame/topology modes.
- Made measured ink an explicit writing-demo option, separate from generic paths
  and planning pen_down annotations. Hardened nested-package inspection and documented
  exact compatibility, legal prerequisites, installation and recovery examples.

# 0.3.0

- Reorganized as an independently installable EngiAxis IA source module; flat native
  asset manifest, original-code MIT license, notices, skill, icon and catalog metadata.
- Added a reserved control queue for stop/status/reconciliation independent of the
  ordinary mutation budget; mutation IDs remain replay-protected without eviction.
- Bound validation to robot/system/joints, tools and loads, scene geometry and
  attachments. Blocked scene mutations during owned runs. Checked attached tool
  bodies against declared environment obstacles.
- Bounded native worker processes, retained explicit unknown outcomes and hardened
  asynchronous stop, event read and persistence failure reporting.
- Made the installation/runtime roots explicit, kept credentials private, checked
  controller reparse paths and added ownership-first installation with file rollback.
- Split native responsibilities and Python transports; added formatting, lint/type
  checks, official MCP client probe, native core regression and release-content tests.
- Excluded native projects, Pack & Go, ABB assets, licenses, keys, raw logs and PDBs
  from public source bundles. Historical 0.2 results do not become new tool claims.
