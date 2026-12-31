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
