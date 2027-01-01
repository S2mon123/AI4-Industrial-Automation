# Module architecture and revision boundaries

- `engiaxis_rs/config.py`: explicit local roots and IPC configuration.
- `discovery.py`, `configure.py`: passive registry/path discovery, exact build/SDK
  gating, user-scoped runtime paths, external settings and credential ACL before write.
- `journal.py`: durable private mutation reservations/results shared across CLI/MCP
  restarts; damaged or unresolved receipts cannot cause an automatic resubmission.
- `contracts.py`, `assets.py`: input schemas and Suite-compatible flat asset verification.
- `service.py`: shared CLI/MCP business dispatch, bounded worker/IPC calls and unknown outcomes.
- `stdio.py`: bounded concurrent JSON-RPC requests, preserving independent stop/status calls.
- `Native.cs`, `StationPersistence.cs`, `StationOperations.cs`: owned station lifecycle,
  proof-before-load and typed path helpers around the public SDK operations.
- `ControllerSession.cs`, `PathValidation.cs`: pinned loopback virtual identity,
  scene/load/attachment fingerprint and discrete interpolation validation.
- `PathEditing.cs`, `ConnectionLifecycle.cs`: atomic default MoveJ/MoveL point updates,
  actual instruction readback, owned-run stop before client release and revalidation.
- `SimulationOperations.cs`, `RuntimeState.cs`, `EvidenceOperations.cs`, `Session.cs`:
  owned run lifecycle, actual samples, bounded stop/error persistence and view/export.
- `RequestLedger.cs`, `LocalBridge.cs`: no-eviction mutation replay records, separate
  control queue, limits, UI-thread dispatch and explicit request IDs on unknown outcomes.
- `VcProvisioner`: installed ABB Installation Manager API only, explicit installation
  and ASCII runtime paths. Its deprecated RW6 APIs remain intentional for this pinned
  2025.3 compatibility target; later APIs require a separate compatibility review.

Private workspace outputs and native Pack & Go are outside source releases. A
station must have the byte-matching proof generated on save before it loads; this
is accidental-scope protection, not a security boundary against a hostile local
user with permission to rewrite configuration and proof files. No arbitrary script,
DLL execution or controller network address is exposed as an agent tool.

The WinForms UI thread is required by the SDK. An OS-frozen RobotStudio UI cannot
be made responsive by the connector's control queue; an IPC timeout remains unknown.
No safety-rated stop or physical robot readiness is claimed. Raw logs and vendor
event text remain private. Public verification summaries include only the necessary
version, limits, counts and artifact digests, without local paths or license identifiers.

SDK/ABI: RobotStudio 25.3.11371.0, net48/x64; RW6 package 6.16.0025. Licensed native
build/tests run separately from public CI, which does not install or activate ABB.
