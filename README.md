# AI4 Industrial Automation

可单独拉取的工业自动化及工程仿真 MCP 源码目录。面向 Windows x64 和隔离 Python 3.12。这里交付的是连接器使用的组件；Suite 面板分类、五端注册、授权和市场发布由接入方完成。PLC候选2.3.0；HMI和上位机保持2.2.0；PowerFactory候选0.2.0。

| 独立目录 | 相对入口 | 健康工具 | 默认工具数 |
|---|---|---|---:|
| [Siemens TIA PLC](MCP/Siemens-TIA-PLC/README.md) | `start_mcp.py` | `plc_bridge_health` | 33 |
| [Siemens TIA HMI](MCP/Siemens-TIA-HMI/README.md) | `start_mcp.py` | `hmi_bridge_health` | 7 |
| [上位机（Visual Studio）](MCP/Siemens-Upper-Computer/README.md) | `src/server.py` | `upper_health` | 9 |
| [PowerFactory 原厂接口](MCP/PowerFactory/README.md) | `start_mcp.py` | `pf_health` | 28 |
| [PCSCHEMATIC Automation V17](MCP/PCSCHEMATIC/README.zh-CN.md) | `scripts/mcp_entry.py` | `pcschematic_health` | 46 |

## 连接器接入

[机器可读目录](catalog.json) 提供 IA 分类建议、模块 ID、中英文名称与介绍、各两条示范、图标、入口参数、环境变量名和 EXE 摘要。以各子目录 `pyproject.toml` 中的 `project.version` 检查版本，不解析 README。安装单位为完整子目录，不是 wheel。每个目录的 `requirements.txt` 是唯一 Python 依赖入口，打包元数据动态读取。固定 MCP 与上位机直接依赖，HMI 的 Pillow 有下限；传递依赖未做完整锁定。可将依赖安装到连接器管理的独立环境，之后不要求 setup、编译或联网。

1. 用绝对路径替换 `{python}` 和 `{module}`，按数组传 argv，每款软件只启动一个 STDIO 进程，工作目录可任意。安装命令：`<python> -m pip install -r <module>/requirements.txt`。PLC/HMI 运行 `<python> -u <module>/start_mcp.py`，上位机运行 `<python> -u <module>/src/server.py`。各目录自带 `SKILL.md`，连同引用资料一起复制。
2. 发送 `initialize`，等响应后发送 `notifications/initialized`、`tools/list`，再用 `tools/call` 调用健康工具。stdout 只传协议消息；日志走 stderr。关闭 stdin 退出。测试使用协议 2025-06-18，本地清单及 EOF 阈值各 5 秒，不是对外 SLA。配置变化后重启服务。不要将健康检查结果等同于已连接设备。
3. PLC/HMI 的 `tools.json` 来自实际原生工具列表；一个入口合并提供设计和维护。每次业务调用按需启动自有桥接，初始化后调用一次并关闭，串行执行，不自动重试。API 检查上限 6 秒，桥接初始化 10 秒，业务调用 600 秒。超时或通信失败后先核对工程状态。`API_LOADED` 仅表示本地程序集通过装载检查；工程和访问权限仍为 `NOT_CHECKED`。`BRIDGE_MISSING/INVALID` 检查整包与散列，`TIA_NOT_FOUND/API_MISMATCH` 检查根目录和版本，`ACCESS_DENIED` 核对模式及授权路径。显式配置错误的上位机只保留健康工具。

## 软件探测与参数

- PLC 和 HMI 仅主入口支持 TIA Portal V21。依次使用 `SIEMENS_TIA_V21_ROOT`、`TiaPortalLocation`、64 位 `HKLM:\SOFTWARE\Siemens\Automation\_InstalledSW\TIAP21\Global` 下 `Path`、`%ProgramFiles%\Siemens\Automation\Portal V21`。前一项已指定但无效时停止，不误选其他安装。可先检查根目录下 `Bin\Siemens.Automation.Portal.exe`，再检查 `PublicAPI\V21\net48`。PLC 需要 `Siemens.Engineering.Base.dll`、`Siemens.Engineering.Step7.dll`；HMI 另需 `Siemens.Engineering.WinCC.dll`。以 `--api-check` 加载结果为准。需要 x64 .NET Framework 4.8、对应的本地软件和 Openness 授权，不要求客户安装 SDK。仅 WinCC Classic，不支持 Unified。V16 仅保留独立旧后端，V18/V19/V20/V21.1 不按已支持处理，不根据其他 TIAP 注册表键切换版本。
- PLC：`SIEMENS_PLC_MODE` 为 `read`（默认）、`create`（新建隔离工程）或 `write`（仅维护已授权工程）。`write` 还需 `SIEMENS_PLC_TEST_PROJECT` 为已存在测试 AP21 的绝对路径。`SIEMENS_PLC_PLAN_PYTHON` 仅覆盖图元脚本解释器，默认使用当前 Python。离线设计检查和导出生成新文件。XML 交换保留。
- HMI：不设置 `SIEMENS_HMI_TEST_PROJECT` 时只读；设置绝对路径后可编译该打开的测试项目，或在它关闭后导入、编译、保存到新副本。保留返回的临时副本时应另行归档。
- 上位机：`SIEMENS_UPPER_PROFILE` 指向本地 JSON，`--profile` 优先；`SIEMENS_UPPER_MODE=read`（默认）或 `write`，显式 `--allow-write` 也可申请写模式。无 profile 默认仅离线。只有合法的明确配置、点表和端点才允许写模式。`SIEMENS_UPPER_PYTHON` 和 settings.json 已退出运行流程。Modbus TCP、已有 S7 输入快照解码和生成模板只需 Python 及其依赖。编译 `net10.0-windows` 需 .NET 10 SDK 或支持该目标的更新 SDK；框架依赖发布需相应 Windows Desktop Runtime。Visual Studio 可选。通过 `upper_environment` 检查 `dotnet --list-sdks`、`--list-runtimes` 和 vswhere。

## 构建与验证

见 [验收记录及复现步骤](VERIFICATION.zh-CN.md)。原 `plugins/chatgpt` 不在源码树重复维护。需要旧版独立插件布局时，执行 `python tools/bundle.py ../codex-compat.zip --codex`，按目录清单生成各模块插件目录、独立清单和 Skill，保留已有 Siemens 兼容名称；宿主需使用已装依赖的 Python。该兼容包不用于 EngiAxis 拉取。源码包：`python tools/bundle.py ../source.zip`，只接受新输出文件。

自有代码见 [MIT](LICENSE)。原生运行库的来源、版权及 SHA-256 见对应 `bridge.json` 与 `prebuilt/NOTICES.txt`。不包含 Siemens SDK、授权文件或实际工程。不依赖 EngiAxis 的私有源码。

## PowerFactory 候选

PowerFactory 模块通过用户本机原厂 Python API 连接 2024，默认只读，仅在明确授权的隔离工作区建模和编辑。目录清单中的 `distribution` 区分软件条目 `powerfactory` 与 Python 发行名 `powerfactory-bridge`。该条目的 CAE 分类为 EngiAxis 接入建议，原有 IA 分类及 Siemens 模块保持。

该模块固定了完整运行依赖版本并提供哈希锁。实际公开 CLI/MCP 进程完成合成网络、原厂教程副本、潮流、数值核对、原厂单线图 SVG、保存重开及安装卸载回归。详见 [PowerFactory 验收](MCP/PowerFactory/docs/ACCEPTANCE.md) 与 [能力矩阵](MCP/PowerFactory/docs/CAPABILITY_MATRIX.md)。不包含原厂二进制、许可、PFD、数据库或手册全文。

西门子开源对比及本轮改进见 [PLC对比报告](MCP/Siemens-TIA-PLC/docs/OPENSOURCE_REVIEW.zh-CN.md)。

## PCSCHEMATIC V17 候选0.6.6

独立源码模块使用 Automation17.0.2.56 x86 / 类型库2.6，Python3.12x64，默认只读。支持真实库绑定、原生可编辑图、声明连接/隔离读回、保存重开、原厂PDF/列表/公式报表、单稳态5/2原生组合及关联机械包络。采购数量、施工柜体条件、任意PLC宏/远端库及现场安全不由限定接口验证扩大为保证。详见[验收摘要](MCP/PCSCHEMATIC/docs/PUBLIC_ACCEPTANCE-0.6.6.md)。

该模块遵循源码树约定：`requirements.txt`为安装入口，完整哈希锁为`requirements.lock`；大依赖缓存不进Git，可在线按锁安装或另备外部wheelhouse。其DLL是随源码和FreePascal运行库许可提供的原创固定报表模块，位于`native-module/prebuilt`，没有厂商二进制/数据库/符号/授权/用户工程。目录条目指向可移植配置入口`scripts/mcp_entry.py`。正式EngiAxis软件登记/source-profile/宿主发行仍由接入维护者评审，不自动改变Suite或其它插件。
