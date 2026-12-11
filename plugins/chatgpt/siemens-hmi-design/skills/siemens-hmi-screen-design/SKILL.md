---
name: siemens-hmi-screen-design
description: Edit TIA Portal V21 classic WinCC screens using SimaticML, compile the chosen HMI, and verify the engineering readback.
---

# 经典 WinCC 画面设计

1. 调用 `Hmi_List` 确定应用目标和画面。多个进程提供 PID。
2. 导出指定的画面或模板。保留原 XML 作为核对依据。
3. 编辑版式 JSON。用版式脚本生成另一份文件，用 PNG 预览检查尺寸和文案。
4. 在明确的目标 AP21 中导入。保留变量、动画和接线。编译前检查画面和所选设备，编译后重新导出核对。经确认后保存工程。
