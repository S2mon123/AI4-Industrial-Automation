# TIA Portal V21 PLC 梯形图编排和离线工程构建

在插件根目录运行 `powershell -File .\scripts\verify-demo.ps1 -TiaRoot "C:\Program Files\Siemens\Automation\Portal V21"`。脚本在临时目录编译插件，使用打包的 DEMO 计划，输出新工程目录和报告路径。下面 CLI 片段的 offline-example.json 位于 examples/v21-lad 中。

## 使用入口

| 入口 | 用途 |
| --- | --- |
| `plc_lad_render_plan` | 校验 JSON，输出 `.s7dcl` 和带网络标题的 `.s7res` |
| `plc_lad_build_offline` | 创建独立 V21 工程，或复制已关闭的 `.ap21`。应用网络、标签和程序，执行原生编译、回读和保存。MCP 需以 `--mode write` 启动 |
| `plc_lad_inspect_topology` | 读取已选 TIA 工程的设备、网络、I/O 范围和 PLC 块清单 |
| `plc_analyze_logic_plan` | 把基线快照分析为独立、可编辑的 PLC 逻辑计划 |
| `plc_build_logic_plan` | 在新 V21 工程中重建设备、逐个创建标签，并按计划中的图元和引脚连线生成程序块。需要写入模式 |
| `plc_import_block_xml` | 在已明确选择的工程和程序块组内导入既有原生 PLC XML |
| `plc_check_lad_design` | 验证从需求编写的设计、网络引用与逐扫描测试，输出可编辑逻辑清单 |
| `plc_build_lad_design` | 从设计清单新建 V21 离线工程，逐项创建标签，生成 LAD，编译并核对原生回读 |

CLI 用于复现同一核心流程。

```powershell
$env:SIEMENS_TIA_V21_ROOT = (Join-Path $env:ProgramFiles 'Siemens\Automation\Portal V21')
$exe = 'C:\path\to\SiemensPlcMcp.exe'
& $exe --lad-render .\offline-example.json .\out_source
& $exe --lad-build .\offline-example.json .\out_project
# 使用已关闭的 V21 基线工程时，计划不填写 catalogCpu
& $exe --lad-build .\plant.json .\out_plant 'C:\path\plant.ap21'
```

输出目录每次使用新路径。构建保留 `stage.txt`、`source`、`readback` 和 `report.json`。只有导入成功、编译无错误且生成的 LAD 主体与原生导出相符，才走保存步骤。出现错误时，报告指出具体阶段。成功项目位于输出目录的 `project`。

## 计划格式 V1

- `plc` 和可选 `station` 用工程中的软件名和站名定位。新建工程需要 `station` 和 `catalogCpu`，例如 `OrderNumber:6ES7 214-1AG40-0XB0/V4.7`。所选 CPU 必须在本机硬件目录中。
- `tags` 声明符号、类型和位地址。支持 Bool、Byte、Word、Int、DInt。现有同名标签必须与计划的类型和地址一致。
- `blocks` 支持 `ob`、`fc`、`fb`。局部数据信号用 `#名称`，全局符号在 `tags` 中声明。普通 FC 调用按依赖排序并拒绝递归。
- `rungs[].branches` 是并联支路列表，支路内部从左到右串联。没有支路表示从母线直接执行。常闭接点填 `closed: true`，数字等值比较填 `equalsValue`。动作有 `coil`、`set`、`reset`、`call`。
- FB 内的 TON 可将唯一的 `IEC_TIMER` 静态实例填在 `timer`，同时提供正整数 `milliseconds` 和普通线圈。
- `documents` 可引入原生 SIMATIC SD 文档。按 UDT、DB、FB/FC、OB 的依赖次序排列，UDT 使用 `kind: "type"`，其余用 `kind: "block"`。填写计划目录内的相对 `.s7dcl` 路径，同名 `.s7res` 会一并复制。复杂系统指令、实例 DB、技术对象和设备报文优先从现有基线或其原生文档复用。
- `network` 为离线组态。每个条目填写 `id`、`device`、`subnet`、`ip` 和 `mask`。设备有多个 PN 口时，必须补 `interface`。可指定 `pnName`、`ioSystem` 或 `controller`，其中 `controller` 引用同子网内配置了 `ioSystem` 的节点 ID。已有 GSD 从站和组态模块从基线继承。
- `replaceBlocks` 默认关闭。开启时只影响此次输出的独立工程，保留已有块所在组。网络端口已经归属于另一子网或 IO 系统时，构建报告冲突。

## 构建与验收

从口述需求起步时使用 `siemens-v21-lad-design`。代理把需求、假设、逐网逻辑和测试编写为 `design.json`，示例为 `examples/v21-lad/direction-design.json`。MCP 用 `plc_check_lad_design` 检查触点/线圈的布尔扫描序列，再用 `plc_build_lad_design` 从空白工程生成和编译。基础设计支持全局 Bool 与本设计的无条件 FC 调用。复杂指令、DB、技术对象和 PROFINET 从站可编写独立图元计划，使用下文的完整生成入口。要只开放新建离线工程能力，以 `--offline-design --mode write` 启动。

完整程序沿用 Openness 的硬件组态、编译和回读接口。分析和生成分两次运行，生成端只读取已批准的本地计划。需要 Python 3.9 或更新版本，并将 `plc_logic_plan.py` 放在 MCP 可执行文件旁。MCP 可通过 `SIEMENS_PLC_PLAN_PYTHON` 定位 Python。

```powershell
& $exe --plc-snapshot 'C:\path\reference.ap21' 'PLC_1' 'S7-1200 station_1' .\private_capture
& $exe --plc-analyze-logic .\private_capture\rebuild.json .\private-plan.json
& $exe --plc-build-logic .\private-plan.json .\private_engineering
```

每个 LAD 网络的 `elements` 声明操作数、指令或块调用。`connections` 按母线、指令引脚、操作数和空接点描述连线。常闭触点使用 `Contact` 和 `{"negatePin":"operand"}`。普通、置位和复位线圈分别用 `Coil`、`SCoil` 和 `RCoil`。实例、指令版本和参数设置与网络一起定义。全局标签使用 Openness 逐项创建，程序块、DB 和 PLC 数据类型使用本次生成的 SimaticML 文档交给 TIA 建立。通用入口同时保留原生 XML 导入，以支持现场既有块交换。

分析和生成支持已实现的 V21 标准 PLC 对象与网络结构，遇到不识别的图元或数据结构应报错。输出包含 `logic-materials/generation.json` 和 `engineering/report.json`。基线、计划和验收工程含工程数据，留在私有工作区。

```powershell
dotnet build -c Release '-p:TiaVersion=21' "-p:TiaPortalLocation=$env:SIEMENS_TIA_V21_ROOT"
python ..\..\scripts\smoke_v21_lad.py .\bin\Release\net48\SiemensPlcMcp.exe ..\..\examples\v21-lad\offline-example.json
```

TIA 安装目录用本机环境变量或注册信息定位。SDK 程序集由 TIA 安装提供。首次无界面启动可能花数分钟，`stage.txt` 显示最后到达的阶段。独立工程离线编译和实际 PLC 上的运行验证属于不同验收环节。

## 依据与范围

| 学习资料 | 用到的规则 |
| --- | --- |
| V21 本地帮助 `TIAPortalOpennessenUS.zip` | 文档导入、回导、子网连接、IO System 与编译 |
| V21 本地 SDK 的 `Siemens.Engineering.Base.xml` 和 `Step7.xml` | 原生类型、方法签名和参数 |
| V21 原生 LAD 文档样例 | 常开/常闭、置位/复位、并联、比较、定时器、调用和工业以太网拓扑 |

- [Siemens V21 SIMATIC SD LAD 格式](https://docs.tia.siemens.cloud/r/en-us/v21/creating-and-managing-blocks/exporting-and-importing-blocks-in-simatic-sd-format-s7-1200-s7-1500-s7-1200-g2/representation-of-lad-program-code-in-simatic-sd-format)
- [Siemens V21 节点属性](https://docs.tia.siemens.cloud/r/es-es/v21/tia-portal-openness-api-para-la-automatizacion-de-flujos-de-trabajo-de-ingenieria/tia-portal-openness-api/funciones-para-redes/llamada-de-los-atributos-de-un-nodo)
- [Siemens V21 SIMATIC SD 导入与导出](https://docs.tia.siemens.cloud/r/en-us/v21/creating-and-managing-blocks/exporting-and-importing-blocks-in-simatic-sd-format-s7-1200-s7-1500-s7-1200-g2/exporting-and-importing-blocks-in-simatic-sd-format-s7-1200-s7-1500-s7-1200-g2)

