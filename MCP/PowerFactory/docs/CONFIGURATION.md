# 配置与故障处理

## 配置项

| 项目 | 默认行为 | 作用 |
| --- | --- | --- |
| `install_dir` | 自动发现 | 可设为安装目录或 PowerFactory.exe 路径 |
| `python_executable` | 当前解释器 | 原厂 worker 使用的 Python |
| `workspace` | 原厂默认本地工作区 | 指定时必须经 `workspace-init` 初始化 |
| `allow_write` | `false` | 允许隔离工作区的模型写入 |
| `username` | 原厂默认用户 | 交给原厂登录机制 |
| `timeout_seconds` | `60` | 单次请求等待时间，范围 1 至 600 秒 |
| `artifact_root` | `runs` | 诊断日志与结果报告位置 |
| `temporary_root` | 系统临时目录 | 可选的会话临时目录父路径，worker TEMP/TMP 和原厂临时目录在该目录下独立生成 |

文件位置由 `--config` 或 `PFBRIDGE_CONFIG` 指定。`PF_INSTALL_DIR` 和 `PF_PYTHON_EXECUTABLE` 提供未在配置文件中指定的安装、解释器默认值。相对文件路径以配置文件目录解析。没有配置文件时，`runs` 相对当前工作目录。

自动发现检查 Windows 卸载注册表及常见安装根目录。存在多份安装时要求明确选择。连接器不会下载 PowerFactory、修改系统 PATH 或安装原厂许可证。

## 显式离线写配置

```powershell
python .\scripts\launch.py workspace-init .\runs\sandbox
```

在包根目录建立单独的 `config.offline.json`。

```json
{
  "workspace": "runs/sandbox",
  "artifact_root": "runs/reports",
  "allow_write": true,
  "timeout_seconds": 60
}
```

使用 `--config config.offline.json` 启动 CLI 或 MCP。先 `pf_connect`，再 `pf_create_demo`，参数包含新工程名和 `confirm=true`。后续只允许修改带有该工作区标记的工程。不要将标记复制进既有生产工作区。

## 常见错误

| 错误码 | 处理方式 |
| --- | --- |
| `INSTALLATION_NOT_FOUND` | 明确提供安装目录 |
| `INSTALLATION_AMBIGUOUS` | 从检测结果中选择所需版本 |
| `PYTHON_ABI_MISMATCH` | 选择安装内有对应模块的 x64 Python |
| `NATIVE_IMPORT_ERROR` | 检查原厂 DLL、解释器 ABI 和安装完整性 |
| `VERSION_UNSUPPORTED` | 增加独立版本适配并完成验收 |
| `LICENSE_ERROR` | 保留 `native_code`，通过原厂 Licence Manager 排查 |
| `DATABASE_BUSY` | 使用独立工作区，或等待原占用会话正常结束 |
| `WORKSPACE_BUSY` | 等待持有该工作区的连接器完成 |
| `WRITE_DENIED` / `PROJECT_SCOPE_DENIED` | 核对本次操作是否已获得离线副本授权 |
| `STALE_RESULTS` | 重新运行当前工程及案例的潮流 |
| `TIMEOUT` / `WORKER_EXITED` | 显式重连并回读，不自动重放写操作 |

原厂 3000 系列错误原样保留编号。连接器不会修改许可容器、激活文件、注册表授权内容或结束他人的原厂会话。

输入数值可能被原厂内部精度量化。例如本机 `plini=1.2` 回读为 `1.2000000476837158 MW`。保存验收使用 `1e-6 MW` 的绝对容差。工程单位可能随设置改变，通用属性工具采用原厂当前单位，AI 必须先读取单位再赋值。

