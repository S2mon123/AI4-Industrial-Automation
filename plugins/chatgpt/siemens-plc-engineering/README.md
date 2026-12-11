# TIA Portal V21 PLC MCP

使用 Windows、TIA Portal V21、STEP 7、Openness 和对应授权。使用本机 .NET SDK 构建 .NET Framework 4.8 的宿主。图元计划流程另需 Python 3.10 或更高版本。

```powershell
& .\scripts\build.ps1 -TiaRoot 'C:\path\to\Portal V21'
.\runtime\v21\SiemensPlcMcp.exe --plc-check-design .\examples\direction-design.json .\design-check
```

Codex 从插件市场安装时会使用独立缓存。先在源码目录执行下面的命令，将 MCP 程序构建到当前 Windows 用户的本地目录。启动插件需要 PATH 中的 Python 3.10+。

```powershell
$out = Join-Path $env:LOCALAPPDATA 'SiemensTiaPlugins\siemens-plc-engineering\2.1.0'
& .\scripts\build.ps1 -TiaRoot $env:SIEMENS_TIA_V21_ROOT -OutputDirectory $out
```


`tia-v21-design` 负责新工程梯形图设计、验证和编译。`tia-v21-plc` 提供工程查阅、标签和程序块维护、源码与 XML 交换，以及编译保存。修改时以 `--mode write` 运行，使用目标 AP21 的路径或对应 PID。新建或恢复的工程使用独立目录。V16 源码作为单独的可选后端，使用本机 V16 SDK 编译。

详细配置与示例见 [V21 梯形图工作流](docs/V21_LAD_WORKFLOW.zh-CN.md) · [V16 后端](src/v16/README.md)。


## 2.1.0 离线 DEMO

共享契约见 examples/demo-contract.json。复现命令、三端配置和 Windows 待验项见随包分发的《西门子三端插件-2.1.0-验收说明》。evidence 目录保留本次实测输出。
