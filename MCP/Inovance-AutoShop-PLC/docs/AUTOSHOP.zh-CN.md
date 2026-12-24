# EngiAxis IA 接入草案

按 AI4 源码提交及外置 autoshop-mcp.lock.json 核验完整 catalog 原始字节和模块 Git tree。独立包包含裁剪后的单条 catalog，另按 ZIP 摘要校验。按目录安装 Python 依赖，替换 argv 占位符。先运行 tests/probe.py，再由宿主验证工具发现、health、示例审查及退出。不要启用现场权限。现有 Siemens 锁不动。

仓库根执行 python tools/bundle.py ../ia.zip --inovance-only 可生成独立源码包。追加 --codex 生成本地市场兼容结构。去掉 --inovance-only 可构建四模块包。EngiAxis 1.6.32 不自动读取新增条目，卡片、授权、签名、五端发布由下游构建端接入。
