# Inovance Offline Review 0.1.0

Independent offline exported-point and declared-binding review: seven STDIO tools, no AutoShop/InoTouchPad installation required. This distribution contains Python/text/SVG only, with no controller/engineering backend, compiled helper, hook implementation or disabled native endpoint.

[中文指南](README.zh-CN.md) · [verification](docs/VERIFICATION.md).

Use isolated Windows CPython3.12 x64: `python -m pip install --require-hashes -r requirements.txt`, then `python -u start_mcp.py`. The 30-package lock selects Windows CPython3.12 and universal wheels. No wheels/interpreter are shipped; standard dependencies may contain platform extensions, so the text-only claim applies to this source distribution.

Set INOVANCE_OFFLINE_WORKSPACE to an existing dedicated local absolute directory with your exports. AUTOSHOP_MCP_WORKSPACE is a compatible fallback. Default demo data is in examples. The host should initialize its workspace. No system groups, security policy or formal host configuration are changed. stdout is protocol only; close stdin to exit.

Tools: inovance_offline_health, inovance_normalize_export, inovance_compare_snapshots, inovance_check_bindings, inovance_batch_review, inovance_generate_report, inovance_validate_contract. Only report generation creates new JSON/Markdown under workspace/reports; source exports stay unchanged. Contract direction/address/device fields are review data, not device access.

Supported inputs are declared CSV/TSV, including H5uTcpMonitor GB2312 comma CSV and UTF16-BOM tabular pairs. Row/hash provenance is retained. Missing access/mapping/scale information remains UNKNOWN. Snapshot differences do not prove program equivalence; InoTouchPad binding review does not create/open/edit native screens or establish runtime behaviour.

Both catalogue prompts map to actual MCP calls in examples/workflows.json. A dedicated source-distribution branch includes only this module and metadata, avoiding even temporary download of unrelated research assets. Research 0.12.x remains separate and blocked; nothing here enables that backend.
