# 0.6.6 source review preparation

AI4 target: `MCP/PCSCHEMATIC/` plus the actual module catalog entry. The independent
plugin contains original native MCP/CLI code, retained legacy provenance/license,
strict protected jobs, tests, technical Skill/docs, lockfiles/wheels and our original
source/build-bound report DLL with Free Pascal RTL notices and rebuild recipe.
It excludes vendor installation/resources/type libraries/database/manual/license,
user projects/reference files, private environments/logs/configuration and local
machine diagnosis. The only packaged DLL is the project-authored module named in
native-module/module.json; no arbitrary binary is admitted.

Current Suite1.17.7 commit6e6a2bc9609a390f833c808db3d23d6cb09769ef has no
pcschematic-automation software entry. Formal integration requires maintainers to
add source/profile/software configuration in their real build and use a genuine
reviewed source commit. `source-profile-proposal.json` gives a concrete proposal,
not a fake runtime-supported registry. Then test an isolated Suite host for source
installation, software discovery, tool mounting, bridge lifecycle and uninstall.
Do not modify a packed runtime or licensing to force activation.

Attach final candidate/source hashes and deidentified public-entry/native results.
Keep exact boundaries: native report design quantities differ from purchase
quantities; the generic5/2 CAD diagram is not fluid simulation; layout envelopes
are not certified enclosure mounting, cooling or safety design; remote libraries
and arbitrary PLC macros need separate evidence. Preserve any remaining
PARTIAL/BLOCKED/NOT RUN results. Static check_integration is not formal Suite
acceptance.

The original user case/frozen candidates stay unchanged and outside the source
review archive. Actual source review status is tracked by its GitHub contribution; no automatic merge or release is performed. Drawing lessons
are added only after the user's visual approval.
