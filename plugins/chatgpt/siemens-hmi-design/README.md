# TIA Portal 经典 HMI MCP

需要 Windows、TIA Portal V21、匹配 WinCC 组件、Openness 和对应的本机授权。源码从本机安装目录引用 API。

```powershell
& .\scripts\build.ps1 -TiaRoot 'C:\path\to\Portal V21'
python -m pip install -r requirements.txt
```

Codex 从插件市场安装时会使用独立缓存。先在源码目录执行下面的命令，将 MCP 程序构建到当前 Windows 用户的本地目录。启动插件需要 PATH 中的 Python 3.10+。

```powershell
$out = Join-Path $env:LOCALAPPDATA 'SiemensTiaPlugins\siemens-hmi-design\2.1.0'
& .\scripts\build.ps1 -TiaRoot $env:SIEMENS_TIA_V21_ROOT -OutputDirectory $out
```


只读 MCP 可枚举和导出已打开的工程。导入前关闭离线测试工程，给 MCP 进程设置环境变量 SIEMENS_HMI_TEST_PROJECT 为该测试 AP21 的绝对路径。调用 Hmi_ImportScreen 并提供相同的 projectPath、明确的 hmiName、kind 和 importPath，省略 portalId。插件先复制整个工程目录到新的临时目录，打开副本、导入并编译，成功才保存。返回 JSON 中 project 指向新工程。失败时丢弃副本。Hmi_SaveProject 独立调用也只编译并保存新副本。Hmi_Compile 仍用于只读检查已打开的工程。

examples/demo-bindings.json 是只读动态点表。scripts/demo_screen.py 从上位机演示的 JSON 快照显示点值，缺失或超过一秒后显示未知。Windows 在 WinCC 工程中按点表配置只读输出域，并单独验证坏质量显示及 Runtime。

DeepSeek Harness 可按 [本机注册示例](dsh-mcp-config.example.yml) 指定自己的插件和 TIA 路径。

```powershell
python .\scripts\list_items.py .\screen.xml
python .\scripts\patch_screen.py .\screen.xml .\layout.json .\edited.xml
python .\scripts\render_hmi.py .\preview.png .\edited.xml
```

`examples/layout.example.json` 说明可用编辑项。按需要导出模板作为控件来源。离线预览用于核对布局和文案。经典面板部分 PLC 符号绑定仍需在 TIA 内完成。SDK 授权与安装按西门子要求使用。


## 2.1.0 离线 DEMO

共享契约见 examples/demo-contract.json。复现命令、三端配置和 Windows 待验项见随包分发的《西门子三端插件-2.1.0-验收说明》。evidence 目录保留本次实测输出。
