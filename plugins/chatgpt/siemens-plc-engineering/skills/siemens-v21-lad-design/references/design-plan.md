# V21 设计清单与构建接口

## 从需求生成的输入

`design.json` 由代理依据用户需求写成。MCP 接收清单路径并确定性地执行校验和生成，工程输出仍可编辑。基础示例见 Siemens 集成包中的 `examples/v21-lad/direction-design.json`。

| 字段 | 写法 |
| --- | --- |
| `version` | 1 |
| `brief` | 原需求或经确认的简要描述 |
| `assumptions` | 列出影响设计的假设和待确认事实 |
| `requirements` | `[{ "id": "R1", "statement": "...", "networks": [{ "block": "Main", "network": 1 }] }]`。网络顺序从 1 开始 |
| `plan` | 已有 V1 LAD 计划。填写 CPU 目录标识、站名、PLC 名、变量、网络组态、Main OB 和所需 FC。空项目的默认 Main 可用 `replaceBlocks: true` 生成覆盖。此入口要求硬件编译，并拒绝既有块文档 |
| `scenarios` | `name`、覆盖的需求 ID `covers`、按扫描顺序列出的 `scans`。每次扫描写 `inputs` 和 `expect`，键使用全局 Bool 变量名 |

`rungs[].branches` 中的每个数组是一条串联支路，多条支路是并联。`closed: true` 表示常闭。`action` 支持 `coil`、`set`、`reset` 或无条件调用本设计中无参数的 FC。网络按顺序执行。每个测试场景从全零开始，输入没有在下一扫描重填时保留上一扫描的值。程序自己写的变量通过输出断言检查。测试执行的是已编排的网络，结果表示布尔逻辑通过。

最小扫描场景示例。

```json
{
  "name": "同时按下时撤销方向",
  "covers": ["R2"],
  "scans": [
    { "inputs": { "Ready": true }, "expect": { "Forward": false, "Reverse": false } },
    { "inputs": { "ForwardButton": true }, "expect": { "Forward": true, "Reverse": false } },
    { "inputs": { "ReverseButton": true }, "expect": { "Forward": false, "Reverse": false } }
  ]
}
```

## 调用顺序

1. 将设计保存到当前任务的本地目录。通过 `plc_check_lad_design(designPath, outputDirectory)` 验证并导出 `design.json`、`lad-plan.json`、`scenario-results.json`。
2. 通过 `plc_build_lad_design(designPath, outputDirectory)` 重新校验同一输入。每次使用新的输出目录。结果位于 `engineering/project`，编译及原生 LAD 比对记录在 `engineering/report.json`。
3. 复杂项目可以直接编写 `planVersion: 1` 的独立图元计划并将其交给 `plc_build_logic_plan`。它还支持 PLC 目录设备、PROFINET 从站、I/O 地址、UDT、DB 与技术对象。此路径按具体技术对象和指令设计测试，不采用上面的布尔扫描器。检查相关 Siemens V21 SDK 文档和当前安装中的目录与指令版本。单独保存需求与网络的审查关系；编译结果不能证明伺服响应。
4. 新 V4.7 CPU 如果提示缺少保密数据密码与 PLC 通信证书，应按该项目的安全组态补齐凭据。示例 CPU 目录版本只适用于示例，实际项目按订货号和固件选。

CLI 对应为 `SiemensPlcMcp.exe --plc-check-design <design.json> <new-output-directory>` 和 `SiemensPlcMcp.exe --plc-build-design <design.json> <new-output-directory>`。标准 MCP 仍提供原生 XML 导入。`--offline-design --mode write` 只公开逻辑校验与新建离线工程接口。

## 编写独立图元计划

- `configuration` 放 PLC 和站名、设备清单、模块槽位、地址及 PROFINET 关联。目录标识和技术对象类型来自西门子目录与 API。设备属性与程序设计分开核对。
- `software[].design` 描述对象类型、接口、初始值和网络。LAD 的 `logic.elements` 中给操作数、指令框或调用命名。再以 `logic.connections` 写母线、元件引脚和操作数的连线。每个元素 ID 在一个网络内唯一。
- 常开触点放 `Contact` 且 `settings: []`。常闭触点放 `Contact` 且 `settings: [{ "negatePin": "operand" }]`。普通、置位和复位输出分别是 `Coil`、`SCoil` 和 `RCoil`。起始连接可写 `[{ "rail": true }, { "element": "EnableContact", "pin": "in" }]`。
- 运动指令的 `version`、实例 DB、引脚和技术对象接口必须匹配所选 CPU。先确定是点动、速度运行还是定位，再设计命令所有权和复位行为。测试记录覆盖用户要求的停稳、换向、故障及通讯中断条件。
- 可用 `plc_logic_plan.py generate <plan.json> <new-output-directory>` 在启动博图前检查接线并生成预览。需要确认某个 Siemens 指令的表示时，使用标准接口文档或已安装 SDK，避免套用其他项目的业务网络。
