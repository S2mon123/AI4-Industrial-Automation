# Siemens-TIA-HMI

独立目录用法：在本目录用隔离的 Python 3.12 安装依赖。连接器已安装依赖时只需执行第二行，入口也支持绝对路径及任意工作目录。

```powershell
python -m pip install -r requirements.txt
python -u start_mcp.py
```

协议：STDIO。用 `python tests/probe.py` 测试握手、工具和退出。真实工程与配置请放在本目录外。`examples/demo-contract.json` 是三端共用的合成示例。工作流程见 [SKILL.md](SKILL.md)。

Windows x64 / .NET Framework 4.8。保留完整 `prebuilt/`、`tools.json` 和 `bridge.json`。无需安装 SDK 或手工编译。`SIEMENS_TIA_V21_ROOT` 指向含 `PublicAPI/V21/net48` 的 Portal V21 根目录；次选 `TiaPortalLocation`，之后依次用 64 位 HKLM `SOFTWARE\Siemens\Automation\_InstalledSW\TIAP21\Global` 的 `Path`、Program Files 默认目录。显式路径有误不回退。即使未安装 TIA 也能列工具。健康检查只验证资产和本机程序集，不连接项目、不确认授权。原生工程操作要求本机产品、Openness 访问和授权。维护者可用 `scripts/build.ps1 -TiaRoot <root>` 构建到 runtime；发布时在整仓运行 `python tools/package.py`。

先调用 `hmi_bridge_health`。只支持 V21 WinCC Classic（Base、Step7、WinCC），不含 Unified。

多面板项目请先在项目打开时调用 `Hmi_List`，核对工程路径和画面列表。把目标的 `targets[].name` 作为 `hmiName`，它可能不同于设备树名称。新建的 Classic 面板应在运行系统设置中指定启动画面；导入画面本身不会设置这个属性。

只读 MCP 可枚举和导出已打开的工程。导入前关闭离线测试工程，给 MCP 进程设置环境变量 SIEMENS_HMI_TEST_PROJECT 为该测试 AP21 的绝对路径。调用 Hmi_ImportScreen 并提供相同的 projectPath、明确的 hmiName、kind 和 importPath，省略 portalId。插件先复制整个工程目录到新的临时目录，打开副本、导入并编译，成功才保存。返回 JSON 中 project 指向新工程。失败时丢弃副本。Hmi_SaveProject 独立调用也只编译并保存新副本。Hmi_Compile 只对同一路径的已授权、已打开测试工程编译，不保存。

examples/demo-bindings.json 是只读动态点表。scripts/demo_screen.py 从上位机演示的 JSON 快照显示点值，缺失或超过一秒后显示未知。Windows 在 WinCC 工程中按点表配置只读输出域，并单独验证坏质量显示及 Runtime。


```powershell
python .\scripts\list_items.py .\screen.xml
python .\scripts\patch_screen.py .\screen.xml .\layout.json .\edited.xml
python .\scripts\render_hmi.py .\preview.png .\edited.xml
```

`examples/layout.example.json` 说明可用编辑项。按需要导出模板作为控件来源。离线预览用于核对布局和文案。经典面板部分 PLC 符号绑定仍需在 TIA 内完成。SDK 授权与安装按西门子要求使用。
