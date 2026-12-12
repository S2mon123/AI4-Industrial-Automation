---
name: siemens-tia-hmi
description: Edit TIA Portal V21 classic WinCC screens using SimaticML, compile the chosen HMI, and verify the engineering readback.
---

# 经典 WinCC 画面设计

1. 先调用 `hmi_bridge_health`，再用 `Hmi_List` 核对工程完整路径和目标。多个进程提供 PID。把 `targets[].name` 对应的 WinCC 软件名作为 `hmiName`，不要猜测设备名。
2. 导出指定的画面或模板。保留原 XML 作为核对依据。
3. 编辑版式 JSON。用版式脚本生成另一份文件，用 PNG 预览检查尺寸和文案。
4. 确认测试面板已设置启动画面。仅对已明确授权且关闭的测试 AP21 调用 `Hmi_ImportScreen` 或 `Hmi_SaveProject`，两者各自创建副本、编译成功才保存副本。不要用第二次调用覆盖第一次的结果。回读时打开返回的副本路径。
