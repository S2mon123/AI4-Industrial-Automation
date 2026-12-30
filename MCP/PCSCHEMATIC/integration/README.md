# EngiAxis integration material — PCSCHEMATIC V17 0.6.6

The module follows the actual AI4 `MCP/<Module>` catalog contract and standalone
`.codex-plugin/plugin.json` / `.mcp.json` wrappers. `catalog-entry.json` is the
module entry, not an overwritten upstream catalog. `source-profile-proposal.json`
is explicitly a maintainer proposal, not a claim that the packed Suite accepts a
new public registry schema.

Read-only review of current Suite1.17.7: commit
`6e6a2bc9609a390f833c808db3d23d6cb09769ef`, commit tree
`fa2af777a664b4a83d4223c7b86a8eab42d6a07a`. The unified runtime is a packed build;
its MCP entry launches Node runtime/connector.mjs with edition suite. The installed
Suite status tool reports that pcschematic-automation is not included. Independent
MCP operation does not add a software entry or prove formal host integration.
No packed runtime, license, other plugin or shared host configuration was changed.

A maintainer must register the real reviewed source commit/profile in the Suite
build, map explicit V17/private-workspace settings, and run isolated installation,
tool mounting, start/stop/error/uninstall acceptance. The candidate supplies actual
entry contracts, dependencies, source/build-bound original report module, technical
Skill and reproducible tests. It does not fabricate a githubRef or bypass host
registration. See SUBMISSION.md and docs/RELEASE-0.6.6.md.

Source contribution is for review; merge, formal Suite integration and market publication remain separate maintainer actions. Vendor resources and private
engineering artifacts are excluded. Drawing lessons still require user approval.
