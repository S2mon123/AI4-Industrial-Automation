# Inovance AutoShop PLC 0.12.1 — local review candidate

**Native execution is blocked pending independent security and vendor-interface review. This is not a marketplace-ready release.** CSV review, binding checks and other offline functions remain available. The 31-tool inventory is preserved; seven tools requiring the community worker explicitly return `NATIVE_BACKEND_SECURITY_REVIEW_REQUIRED` before modifying a workspace or launching that worker. No environment override grants approval.

This patch fixes the 0.12.0 distribution defect: the two worker JSON files and their lock use canonical Git LF bytes. Exact-byte verification remains mandatory for all four assets; a missing/changed file, CRLF substitution or incomplete lock is rejected. `autoshop_health` reports `worker_asset_integrity` separately from native availability. A verified hash is not a safety or vendor-approval claim.

Install the complete module with an isolated Windows CPython 3.12 x64 environment using `python -m pip install --require-hashes -r requirements.txt`; start `python -u start_mcp.py`. `AUTOSHOP_MCP_WORKSPACE` selects a dedicated absolute workspace. Tool discovery and CSV checking do not require AutoShop. Native binaries remain in this quarantined review source to reproduce the integrity issue; do not treat their inclusion as approval for enterprise distribution.

For maintainers: `python tools/inovance_assets.py --update` at repository root is an explicit build-time normalization/lock update. `python tools/inovance_assets.py` and the source bundler reject invalid assets. Runtime verification never normalizes or repairs bytes.

[中文](README.zh-CN.md) · [maintainer response and distribution evidence](docs/MAINTAINER_REVIEW_0.12.1.zh-CN.md) · [security status](docs/SECURITY_REVIEW_0.12.1.zh-CN.md) · [licences](THIRD_PARTY_NOTICES.md).

0.12.0's native compiler/LD/ST evidence is historical and scoped to that test environment. No native vendor compiler is executed or claimed PASS in 0.12.1. InoTouchPad native editing remains unverified. No device connections, downloads, elevation or GUI automation are provided by this task.
