# Verification boundaries

Run from this module with a Python 3.12 development environment:

```powershell
uv sync --frozen --group dev
uv run ruff check engiaxis_rs scripts tests
uv run ruff format --check engiaxis_rs scripts tests
uv run ty check engiaxis_rs
uv run pytest -q
uv run python tests/probe.py
python scripts/verify_package.py
dotnet run --project tests/NativeCore/NativeCore.csproj -c Release
```

The official MCP client probe checks a real STDIO process from an unrelated cwd.
It calls offline planning, not a native simulation. Unit tests cover bounded
control capacity, schema rejection, unknown outcomes without retries, malformed
JSON-RPC IDs, path containment and nested release-content rejection. NativeCore
tests the actual C# ledger and path policy without ABB dependencies.

`scripts/verify_install.py --robotstudio-root <installation>` uses an ephemeral
copy of executable **version metadata only**, never launches that copy, and tests
descriptor ownership, repeat install, conflict-before-write and uninstall in a
Chinese path. This is not a fresh-machine RobotStudio Add-In load test.

Native development acceptance is explicit and requires legally usable matching ABB
software and runtime entitlement. Install the candidate, start a dedicated empty
RobotStudio process, create a new controller with rs_controller_create, and run:

```powershell
python scripts/native_acceptance.py --controller <relative-created-system-directory>
python scripts/native_budget_regression.py
```

The first performs blank station authoring, load invalidation, original RAPID
compile/readback, save-close-reopen and actual writing samples. The second is an
intentional mutation-budget exhaustion test; it cancels its own run and requires
a fresh bridge session before additional mutations. No physical controller is used.
Results remain in the private workspace. Per-tool summaries must match both
connector version and native binary hash; failed and historical versions are not
automatically promoted to PASS.

Raw Pack & Go, backup, license/key material, user projects and machine paths never
enter public source releases. The source release verifier also checks nested ZIP
payloads; local native export is distinct from redistribution permission.

Continuous/self-collision certification, physical process physics, all robot
variants, all CAD translators and an actual EngiAxis desktop registration remain
outside this acceptance scope unless separately recorded. The released Suite
manifest checker can be tested offline without claiming desktop host registration.
