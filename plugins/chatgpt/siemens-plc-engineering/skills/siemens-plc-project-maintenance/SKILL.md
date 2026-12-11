---
name: siemens-plc-project-maintenance
description: Inspect and maintain PLC code and tags in a specific Siemens TIA Portal V21 project through local Openness.
---

# PLC 工程维护

1. 确认项目路径、控制器和软件。用 `plc_health` 和 `plc_software_summary` 核对。
2. 查阅块、标签及其引用。需要修改时把相关块导出到本机新目录，保留核对用副本。
3. 在明确的目标工程中导入源码或 XML。编译并回读后再保存。
