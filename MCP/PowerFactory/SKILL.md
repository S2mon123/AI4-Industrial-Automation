---
name: powerfactory-source-module
description: Use the independent PowerFactory native API source module through MCP or its persistent CLI, with read-only defaults and authorized offline modelling.
---

# PowerFactory 源模块

在选择工具、解释结果或建模前，读取 [完整操作技能](skills/powerfactory-connector/SKILL.md)。参数契约位于 `tools.json`，能力与验收边界位于 `docs/CAPABILITY_MATRIX.md`。

MCP 入口为 `start_mcp.py`，CLI 入口为 `cli.py`。调用 `pf_health` 只能检查环境，`pf_connect` 才验证原厂应用和当前许可模块。宿主仍须按实际版本和合法许可运行。

用户已有明确的离线副本授权时，按该授权执行，无需重复确认。配置许可不扩大用户授权范围。默认不允许写入，写操作需要初始化的独立本地工作区和逐次 `confirm=true`。
