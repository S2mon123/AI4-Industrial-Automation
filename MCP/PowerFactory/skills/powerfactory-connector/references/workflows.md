# 已验证工作流与限制

完整版本与证据见 [验收报告](../../../docs/ACCEPTANCE.md)，配置见 [配置说明](../../../docs/CONFIGURATION.md)。

MCP 会话可连续执行多个工具。CLI 在单次 `batch` 内保留原厂应用。普通 `call` 结束后会关闭 worker，所以跨命令保存的 `run_id` 不能继续用于新会话。

默认 `/readonlymode` 不持久化项目变化。离线写入工作区必须由 `workspace-init` 在空目录初始化。`pf_create_demo` 创建标记合成工程，`pf_copy_project` 创建可编辑副本。保存后通过关闭、重开、激活和属性回读验证持久化。

出现 `TIMEOUT`、`WORKER_EXITED` 或 `WORKER_DISCONNECTED` 时，写入结果可能不确定。先重连、明确工程与案例、回读目标属性，再判断是否仍需写入。

