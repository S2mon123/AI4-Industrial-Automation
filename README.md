# AI4 Industrial Automation

面向 Siemens TIA Portal 的工业工程辅助工具集。通过 MCP 将工程查阅、源码生成、画面编辑和离线联调接入 Codex 等支持 MCP 的客户端。

| 插件 | 版本 | 功能 |
| --- | --- | --- |
| [Siemens TIA PLC](plugins/chatgpt/siemens-plc-engineering/) | 2.1.0 | TIA Portal V21 梯形图设计、工程维护和验收脚本，另含可选 V16 后端 |
| [Siemens TIA HMI](plugins/chatgpt/siemens-hmi-design/) | 2.1.0 | WinCC Classic 画面导出、离线编辑与预览，在隔离工程副本中导入、编译和保存 |
| [上位机（Visual Studio）](plugins/chatgpt/siemens-upper-computer/) | 2.1.0 | Modbus 点表与联调、默认只读的 MCP、WinForms 监视起步模板 |

请按各插件 README 安装。PLC 和 HMI 的原生功能需要 Windows、本机安装的 Siemens 软件、匹配的 Openness 接口及对应授权；本仓库不分发 Siemens SDK 或运行时。

## Codex 插件目录

此仓库的插件市场清单为 [marketplace.json](.agents/plugins/marketplace.json)。在 Windows 本机按各插件 README 构建 PLC 和 HMI 的 MCP 程序、安装上位机依赖，然后将仓库作为本地插件市场添加到 Codex，并从中选择所需插件。

GitHub 仓库可以在 Codex 的添加插件市场界面中填入 `S2mon123/AI4-Industrial-Automation`，Git ref 填 `main`。TIA Openness 授权及安装路径由本机管理。

## 演示与验证

三个插件目录里的 `examples/demo-contract.json` 是同一份虚构点表。公开演示使用 LAD 逐扫描模拟、本机回环 Modbus 及 JSON 状态快照。离线验证覆盖点表一致性、上位机的请求和结果区分、HMI 副本保护；离线结果不等同于 TIA V21、WinCC Runtime 的原生验收。见[公开版验收指南](VERIFICATION.zh-CN.md)。

本仓库不包含实际项目。请先在独立测试工程或模拟环境中验证，不要把示例直接用于在线设备控制或安全联锁。

## 许可证

源码包保留各自随附的 MIT 许可证。Siemens 软件与 SDK 不在此许可范围。
