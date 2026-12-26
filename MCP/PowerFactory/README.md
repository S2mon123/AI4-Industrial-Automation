# PowerFactory Native API MCP 0.2.0

独立的 PowerFactory 原厂 Python API 模块，提供 MCP Server、持久 CLI、共用桥接核心和 AI Skill。默认只读，建模与编辑限定在明确授权的隔离本地工作区。

## 安装与运行

本机实测组合为 Windows x64、PowerFactory 模块 `24.0.2`、可执行文件 `24.0.2.0` 和 CPython 3.12.7 x64。安装目录内有多个 ABI 模块，桥接在连接前核对解释器和对应原厂 pyd。其他版本未作为通过项。

```powershell
python -m pip install -r requirements.txt
python cli.py health
python cli.py tools
python start_mcp.py
```

`start_mcp.py` 使用 MCP stdio。实际 source 目录可以独立拉取，运行时将本目录 `src` 加入模块路径，不要求先安装本模块 wheel。严格依赖摘要位于 `runtime-requirements-lock.txt`，固定版本普通清单用于现有 EngiAxis requirements 解析器。

```powershell
python -m pip install --require-hashes -r runtime-requirements-lock.txt
python cli.py batch examples/inspect.json
python cli.py session
```

持久 CLI 的 stdin/stdout 每行一个 JSON。

```json
{"id":1,"tool":"pf_connect","arguments":{}}
{"id":2,"tool":"pf_list_projects","arguments":{}}
```

后续操作使用成功响应返回的对象完整路径和 run_id。关闭 stdin 会结束该会话。单次 `call` 会在退出时关闭应用。

## 配置与工作流

配置文件由 `--config` 或 `PFBRIDGE_CONFIG` 指定，未指定的安装可由 `PF_INSTALL_DIR` 提供或自动发现。多份安装需要明确选择。环境检查成功不代表原厂应用或许可证已经连接，`pf_connect` 才创建独立 Engine 会话。

原厂 GUI 中已打开的工程不会被外部 Engine 接管。已有 PFD 可通过 `pf_import_project` 复制到隔离工作区，原文件保持不变。GUI/ComPython 嵌入启动未完成验收。

```powershell
python cli.py workspace-init runs/sandbox
```

显式配置本地 `workspace` 和 `allow_write=true`，在用户已经授权的写工具调用中传入 `confirm=true`。工作区和工程标记限制写入范围。`temporary_root` 可选择会话临时目录父路径，变更仅作用于自有 worker 的 TEMP、TMP 和临时 INI。

核心工作流使用 `pf_create_demo` 或 `pf_import_project`、`pf_copy_project`、`pf_prepare_load_flow`、`pf_run_load_flow`、`pf_read_results`、`pf_native_report` 与 `pf_save_project`。原厂单线图 SVG 通过 `pf_export_diagram` 输出，连接器电压图由 `pf_export_results` 单独生成。

## 验收与边界

- [能力矩阵](docs/CAPABILITY_MATRIX.md) 给出 39 项实现和验证映射。
- [公开入口验收](docs/ACCEPTANCE.md) 汇总 CLI 45 阶段和 MCP 47 阶段的实际原厂结果。
- [清理后的实际证据](docs/validation/) 保留数值、返回码、摘要和范围，本机路径已替换为占位符。原始日志保留在贡献者本机。
- [原厂依据](docs/SOURCES.md) 记录文档及接口来源，不包含原厂文档正文。

```powershell
python -m pip install -e '.[mcp,dev]'
python -m pytest -q
python scripts/acceptance_entrypoints.py --output runs/public-check
```

公开入口脚本通过子进程通信，不导入 Controller、NativeSession 或原厂模块。它创建新工作区，运行合成小电网和已合法安装的原厂 LoadFlow.pfd 副本，比较电压和线路功率，保存重开并验证原厂 SVG。缺少安装、合法许可或示例文件时记录 BLOCKED。

储能仅验证 ElmGenstat 的静态正负注入。SOC/RMS、专用直流 Battery、PV 独立建模、三绕组、标准 PDF 模板和 2025/2026 尚未验收。正式 EngiAxis 面板、分类授权、发布和多端同步需要接入方单独完成。

本模块不包含原厂程序、pyd、DLL、数据库、示例 PFD、许可凭证或手册全文。原创代码采用本仓库 MIT，第三方依赖和用户原厂软件遵循各自的许可。
