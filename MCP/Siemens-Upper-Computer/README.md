# Siemens-Upper-Computer

独立目录用法：在本目录用隔离的 Python 3.12 安装依赖。连接器已安装依赖时只需执行第二行，入口也支持绝对路径及任意工作目录。

```powershell
python -m pip install -r requirements.txt
python -u src/server.py
```

协议：STDIO。用 `python tests/probe.py` 测试握手、工具和退出。真实工程与配置请放在本目录外。`examples/demo-contract.json` 是三端共用的合成示例。工作流程见 [SKILL.md](SKILL.md)。

`upper_health` 返回 OFFLINE（无 profile）、CONFIGURED（有端点但未连接）或配置错误。`--profile` 优先于 `SIEMENS_UPPER_PROFILE`；推荐绝对路径。profile 中的 contract 和 app 路径相对于 profile。显式配置损坏时只注册健康检查，不回退、不写入。`SIEMENS_UPPER_MODE=write` 或 `--allow-write` 须配合明确的 profile、端点和点表。默认 read。兼容 `launch.py` 使用当前解释器，已取消 settings.json 和 `SIEMENS_UPPER_PYTHON`，连接器不用 setup.ps1。

只做 Modbus、快照解码或生成模板不需要 Visual Studio 或 .NET SDK；编译及运行要求见下。

| 工具 | 功能 |
| --- | --- |
| `upper_health`、`upper_project_info` | 核对本机项目源码、发布件和命令连接配置，不启动应用 |
| `upper_environment` | 读取 Agent 所用的 Python、.NET SDK、桌面运行时、Visual Studio 工作负载和已关联项目的开发及发布依赖 |
| `upper_new_winforms_starter` | 在新目录生成可编辑的 WinForms 监视项目，可同时编译。样例数据来自模拟 |
| `upper_contract`、`upper_check_bindings` | 按实际点表核对画面显示与写入绑定 |
| `upper_read_snapshot` | 按点表定义的连续 Modbus 读组取值。报文失败时该组为未知 |
| `upper_decode_s7_inputs` | 接收已有 I 区字节和起始字节号，按位号和极性解码。S7 采集由原上位机或其他已配置的现场工具执行 |
| `upper_plan_writes` | 离线验证写入清单、顺序、所有权和值域 |

Modbus 点表填写零基 `offset`、数据类型、缩放和字序。S7 点表独立填写 `byte_offset`、`bit` 和 `active_high`。`examples/contract.json` 和 `examples/profile.json` 可用于理解格式。项目文件与点表保存在本地配置目录，通用插件 ZIP 不包含现场数据。

写模式需用完整的项目配置启动才公开 `upper_apply_writes`。默认的插件注册始终只读。该工具按清单顺序写入，回执失败会返回已确认步骤和未知步骤，不重放请求。

## 原上位机发布版和 WinForms 开发

新建项目时，可以这样交给 Agent。

> 读取我的上位机开发环境，在指定的新目录创建一个 WinForms 模拟监视项目，编译后告诉我工程入口和模拟验证方法。

Agent 可先调用 `upper_environment`，再调用 `upper_new_winforms_starter`，传入新目录及 `compile_after_create=true`。起步工程包含标准 WinForms 项目、入口、状态模型、界面和 Visual Studio 配置。项目可模拟有料、空闲和故障。接实物时，按目标 PLC 的型号、通信协议、点表和动作握手实现适配。已有项目配置可填写本地 `app.source_project` 和 `app.release_executable`，相对路径按配置文件所在目录解析。

如 Python 依赖还未安装，可直接运行 `python .\src\env_report.py --profile <本地项目配置.json>`。仅检查本机工具时可省略 `--profile`。

运行现有 WinForms 发布版时，运行环境取决于其 `.runtimeconfig.json`，完整发布目录需保留。可用下面的脚本检查应用架构、相应版本的运行时和发布依赖。针对本次核对的 `net10.0-windows` 项目，运行需要 .NET Desktop Runtime 10 x64，命令行开发可安装 .NET 10 SDK。要编辑窗体，可用 Visual Studio 2026（18.0 起）并通过 Visual Studio Installer 导入 `examples/visual-studio.vsconfig`。[.NET 下载](https://dotnet.microsoft.com/en-us/download/dotnet/10.0) · [Visual Studio 版本要求](https://learn.microsoft.com/dotnet/core/install/windows)

```powershell
python .\scripts\check_winforms_release.py 'C:\path\release\PLCUpperComputer.exe'
python .\scripts\build_winforms.py 'C:\path\source' 'C:\path\release' 'C:\path\new-output'
```

脚本适用于平铺的 WinForms C# 源码，从指定本地发布目录读取依赖。使用新目录生成可检查的源码副本和发布输出。项目已有完整解决方案时可以在副本上使用原工程的正常构建流程。
