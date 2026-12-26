# Repository Guidelines

## Project Structure & Module Organization

`src/powerfactory_bridge/` contains the shared controller, strict parameter contracts, environment discovery, CLI, and MCP transport. Native calls belong in `adapters/pf2024.py`. Keep future release adapters separate. `scripts/` holds installation, launch, packaging, and native acceptance utilities. `tests/` covers contracts, workspace boundaries, reports, and transport. `examples/`, `docs/`, and `skills/powerfactory-connector/` provide configuration, engineering references, and AI guidance. Generated experiments belong in ignored `runs/` or `.local-research/` directories.

## Build, Test, and Development Commands

- `python -m pip install -e '.[mcp,dev]'` installs development dependencies.
- `python scripts/launch.py health` inspects installations and interpreter compatibility without starting an engine.
- `python -m pytest -q` runs automated unit and MCP transport tests.
- `python -m ruff check src scripts tests examples` checks imports and Python style.
- `python -m ruff format src scripts tests examples` applies formatting.
- `python scripts/native_acceptance.py` creates a fresh offline database and performs licensed native acceptance.
- `python scripts/package_release.py` builds versioned source and offline bundles from explicit package inputs.

## Coding Style & Naming Conventions

Use four spaces, Python type hints where they clarify interfaces, `snake_case` functions, and `PascalCase` classes. Ruff targets Python 3.10 and a 100-character formatting width. Preserve vendor class and attribute names exactly. Public tools use the `pf_` prefix and share their schemas through `contracts.py`. Return stable structured errors through `BridgeError`. Keep diagnostics off MCP stdout.

## Testing Guidelines

Name tests `test_*.py`. Fake native objects validate wrapper behavior only. Record licensed API tests separately with PASS, FAIL, BLOCKED, or NOT RUN and retain their transcripts. No numerical coverage threshold is currently configured. Test meaningful failure behavior, including stale results, denied writes, malformed requests, and worker timeouts. Use native precision when choosing numeric tolerances.

## Commit & Pull Request Guidelines

This new module has no Git history establishing a commit convention. Use concise imperative subjects such as `Add native result comparison`. Describe behavior, affected tools, validation commands, and tested PowerFactory builds in pull requests. Include report or diagram evidence for rendering changes. Link related issues when available.

## Native Engineering Boundaries

Default to read-only operation. Persist changes only in explicitly authorized, initialized offline workspaces. Never replay a timed-out write automatically. Keep vendor binaries, manuals, databases, credentials, and generated environments out of release archives.

