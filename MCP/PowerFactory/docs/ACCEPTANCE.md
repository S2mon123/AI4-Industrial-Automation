# PowerFactory 0.2.0 验收摘要

## 实际原厂结果

本机通过公开进程入口测试 Windows x64、原厂 PowerFactory `24.0.2` / `24.0.2.0` 和 CPython 3.12.7 x64。独立 SP 标签未从接口或文件信息确认。

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 安装后 CLI 合成网络 | PASS，45 阶段 | [CLI 记录](validation/public-entry/cli/acceptance.json) |
| 安装后 MCP 原厂教程副本 | PASS，47 阶段 | [MCP 记录](validation/public-entry/mcp/acceptance.json) |
| 默认原厂只读及桥接拒写 | PASS | [只读记录](validation/readonly.json) |
| 安装、pip check、重定位、卸载保护 | PASS，14 检查 | [安装记录](validation/installation.json) |
| 核心代码与实测候选相同 | PASS | [源码摘要](validation/core-source.json) |
| 自动化测试 | PASS，47 测试 | [测试输出](validation/automated-tests.txt) |

记录清理了贡献者本机路径。数值、原厂返回码、对象引用关系、SDK 摘要和验证范围保持。重新运行时产生新工作区、对象路径和 run_id，不应直接复用证据中的占位路径。

## 计算与导出

合成 20 kV 双母线网络完成原厂潮流，并对 9 个结果进行直接属性与原厂 ElmRes/ComRes CSV 核对。原厂 LoadFlow.pfd 副本包含 8 母线、10 线路、2 台两绕组变压器、3 台同步机和 7 个负荷，对 66 个结果核对，绝对容差 1e-6。

两条提取路径来自同一次原厂求解，不等价于独立求解器验证。教程中的变压器、同步机已回读类型、连接、输入与功率，独立从零建模及动态机器校核仍未完成。

导入原文件摘要不变，副本编辑后保存、关闭、重连，回读修改值并再次计算。原厂单线图经 IntGrfnet.Show 和 ComWr.ExportGraphicTab 输出 64,882 字节 SVG，含 400 个图形元素，不依赖 Computer Use、鼠标键盘、屏幕截图或 Application.Show。

## 已知限制与失败记录

外部 Python 内嵌套 ComPython 被原厂拒绝，记录 [嵌入限制](validation/embedded-constraint.json)。SOC/RMS/EMT、PV 独立案例、三绕组、专用电缆系统、标准 PDF、PFD 导出、其他版本及正式宿主注册为 NOT RUN 或未实现，见 [39 项矩阵](CAPABILITY_MATRIX.md)。

早期回归发生原厂 4013 数据库错误及一次外接盘断开中断。没有将其认定为已经定位的原厂缺陷。增加临时快照清理、上下文切换后重取句柄、写入刷新和会话临时目录控制后，在恢复的本机工作区完成最终安装版回归。失败日志与原始工程保留在本机，未上传原厂数据库或含机器信息的完整日志。
