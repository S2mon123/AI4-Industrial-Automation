# Siemens-TIA-PLC 2.3.0（候选）

独立目录用法：在本目录用隔离的 Python 3.12 安装依赖。连接器已安装依赖时只需执行第二行，入口也支持绝对路径及任意工作目录。

```powershell
python -m pip install -r requirements.txt
python -u start_mcp.py
```

协议：STDIO。用 `python tests/probe.py` 测试握手、工具和退出。真实工程与配置请放在本目录外。`examples/demo-contract.json` 是三端共用的合成示例。工作流程见 [SKILL.md](SKILL.md)。

Windows x64 / .NET Framework 4.8。保留完整 `prebuilt/`、`tools.json` 和 `bridge.json`。无需安装 SDK 或手工编译。`SIEMENS_TIA_V21_ROOT` 指向含 `PublicAPI/V21/net48` 的 Portal V21 根目录；次选 `TiaPortalLocation`，之后依次用 64 位 HKLM `SOFTWARE\Siemens\Automation\_InstalledSW\TIAP21\Global` 的 `Path`、Program Files 默认目录。显式路径有误不回退。即使未安装 TIA 也能列工具。健康检查只验证资产和本机程序集，不连接项目、不确认授权。原生工程操作要求本机产品、Openness 访问和授权。维护者可用 `scripts/build.ps1 -TiaRoot <root>` 构建到 runtime；发布时在整仓运行 `python tools/package.py`。

先运行 `plc_bridge_health`。只支持 V21 STEP 7；Base、Step7 均须匹配。`plc_health` 另外枚举本机 Portal。`SIEMENS_PLC_PLAN_PYTHON` 可覆盖图元脚本使用的解释器，默认与入口相同。

| SIEMENS_PLC_MODE | 工程权限 |
|---|---|
| read（默认） | 查阅、导出、检查设计、生成离线文件；输出使用新位置。 |
| create | 在新目录构建工程，不授权修改已有 AP21。 |
| write | 仅允许维护 `SIEMENS_PLC_TEST_PROJECT` 指明并已打开的测试 AP21（绝对路径）。不授权新建。 |

原 `tia-v21-design` 和 `tia-v21-plc` 合并。保留原工具名及原生 XML 导入；不再向标准入口传旧的 `--offline-design --mode write`。独立 EXE 的开发命令不作为连接器入口，也不受 Python 外层权限约束。不要将其作为任意命令执行工具交给代理。

- [梯形图设计清单](references/design-plan.md) · [工程工作流](docs/V21_LAD_WORKFLOW.zh-CN.md)
- 用 `plc_check_lad_design` 校验 `examples/direction-design.json`，将 `outputDirectory` 设置为尚不存在的绝对路径。执行 `python scripts/test_demo_scan.py` 进行布尔扫描测试。
- [V16 旧后端](src/v16/README.md) 独立运行，未接入 V21 入口。跨目录的三端契约测试仅在整仓运行。

## 2.3.0新增

PLC标准入口33工具。新增从SCL新建离线AP21并原厂编译、保存重开核对；带依赖的源码落盘导出；带对象路径、父子层级的结构化编译诊断。旧编译工具的真实错误也会返回MCP失败。MCP运行库保持2.2.0，NuGet传递依赖由packages.lock.json锁定。

见 [开源对比、许可与采纳项](docs/OPENSOURCE_REVIEW.zh-CN.md) 和 [使用、实测与复现](docs/SCL_DIAGNOSTICS.zh-CN.md)。本轮SCL仅实测V21 2100.0.121.1 / S7-1214C V4.2的两个合成内部FC；不扩大到其他版本、CPU或现场运行。
