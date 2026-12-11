---
name: siemens-v21-lad-design
description: Design Siemens TIA Portal V21 PLC ladder programs from spoken or written requirements. Produce editable JSON, validate interlocks and sequences, build a new project via Openness, compile, and inspect the native readback. Use when no donor program is needed.
metadata:
  requires-mcp: "siemens-v21-lad-design"
---

# TIA Portal V21 梯形图设计

## 从需求到清单

1. 将用户的话写成可验收条目。记录输入来源和有效极性、输出含义、启停规则、互锁、换向条件、故障响应、复位与断电恢复。区分已确认事实与设计假设。缺少关键设备订货号、固件或现场接线时，可以先设计逻辑并把未分配的接口标明。
2. 先规划 PLC 扫描顺序、状态转换和输出的唯一写入者，再为每个网络选择触点、线圈、比较、指令、实例与接线。把可核对的需求编号、网络编号与测试场景写入同一份 JSON。不要用自然语言猜物理输出地址或安全回路。
3. 对使用全局 Bool 的逻辑，按 [V21 设计清单](references/design-plan.md) 写 `design.json`。用 `plc_check_lad_design` 验证变量、网络和逐扫描预期。对复杂 FB、DB、技术对象与多引脚指令，按同一引用选择独立图元计划并使用 `plc_build_logic_plan`，另设计能覆盖相应指令的测试。已有工程修改或直接导入既有 XML 则使用西门子 PLC 通用操作流程。

## 构建与交付

- 通过 `plc_build_lad_design` 或独立图元计划从新目录创建离线工程。按真实设备目录标识设置 PLC 与从站，使用用户提供的项目 IP、掩码和 PROFINET 名称。V90 PN 应核对设备目录或已安装 GSDML、报文、技术对象版本与驱动及编码器绑定。
- 构建报告与原生回读都要检查。交付原需求、设计清单、工程、编译结果与测试证据，明确区分布尔逻辑检查、TIA 编译、驱动仿真和实机验证。
- 当使用现有设备或活跃工程时，以项目路径和设备标识核对操作对象。为新项目设计的 MCP 入口只创建离线工程。下载、在线改值和现场联动属于用户另行授权的调试操作。
