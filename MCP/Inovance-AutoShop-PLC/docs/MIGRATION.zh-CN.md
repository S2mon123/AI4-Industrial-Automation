# 0.2.0 · V21 工程迁移和逐步组装

这是本地离线工程模型。输出没有 HCP、HCPP、HMIPROJ，也没有电机、通信或机器人驱动。代码和画面必须经目标环境重新组态、编译和验证。禁止将草稿用于生产设备。未使用 Computer Use、私有格式修改或运行时 GUI 自动化。

## 三个入口

1. 从空模型开始，调用 autoshop_assemble。每次 steps 为 1–500 条操作，prior 为上次返回的 directory。每次产生新修订。tests/test_assembly.py 中 RUNG 展示如何建新块、插入触点、线圈和操作数、连线。屏幕走 screen → widget → event，源代码走 source。完成后将目录下 assembly.json 相对路径交给 autoshop_import_openness 的 folder，即可生成预览和草稿。保留旧文件方便回退。支持的数组结构见 src/assembly.py 的 instructions 函数。所有路径只允许在指定工作区内。
2. 已有 V21 XML 时，使用 autoshop_build_stage。folder 为导出目录相对路径，依次传入 components、connections、screens、code，从第二次起用 prior 传上次输出目录。每阶段校验源文件哈希、前一阶段及其输出摘要，最后校验重建模型等于起始模型。也可将同一目录直接传给 autoshop_import_openness 进行批量转换。两种方式共享解析器和翻译器，一致性不能证明目标 PLC 行为正确。
3. 从 AP21 开始，调用 autoshop_migrate_project。需要本机已授权 TIA Portal V21，Step7、WinCC 和 V21 PublicAPI 的 net48 DLL，以及 .NET Framework 64 位 csc.exe。设置 SIEMENS_TIA_V21_ROOT 为本机 Portal V21 目录，AUTOSHOP_TIA_SOURCE 为允许读取的唯一 .ap21 绝对路径。把完整工程文件夹放进受信的 AUTOSHOP_MCP_WORKSPACE 独立子目录，project 参数为相对路径。工具在新的 builds 子目录编译自有 C# 导出器、复制项目、通过 Openness 无界面打开副本、导出、关闭。需要本机用户在 TIA 弹窗中核对后授权。授权超时后核实后台状态，不自动重试。进程首次启动及导出可能超过宿主默认超时。当前限根设备、递归 PLC 块和表、HMI 根画面和变量表。缺设备选型、网络拓扑、技术对象、子目录画面等必须补做。不会自动将 PROFINET 组态转换为 EtherCAT。

可传 receipt 使用已采集的本地导出，校验项目完整目录哈希及 XML 文件摘要，返回 checked_cache。回执是本地一致性记录，不是数字签名。新读取应返回 live_openness。其他项目请勿复用湿度项目的回执。只处理可信项目，导出目录、生成的代码和日志属于项目资料，不得随插件分发。

## 使用和复核

- humidity 默认 false。仅本次湿度项目打开，按 1280×800 与 1024×768 分组，另外生成四工装、两箱的 16 步示例。它按 FixtureFlow 的顺序回放，未运行原 PC 程序，也不执行完整 PLC 扫描。
- 代码按网络顺序翻译常用触点、线圈、传送、比较、算术、边沿、MUX、扫描间隔计时。SCL 是针对本例的词法转换。仅内部符号，未自动分配物理 IO。须复核类型转换、初始值、溢出、块调用、扫描时序、字位语义、特殊数据类型及原生指令。review-required.json 汇总已识别待适配项，不能视为穷尽。
- HMI-source.csv 和 HMI-candidates.csv 是审查表。preview.html 供本地查看及简单事件回放。显示字体、渐变、动态使能和报警未完整模拟，SetTag 和 SetBit 只在页内生效。真实地址须来自最终编译导出。inotouchpad_filter_monitor_csv 接受 source 和 symbols，在普通版实测 13 列 CSV 内筛选并回读。不会推断 UB、寄存器地址或访问权限。导入重名变量可能覆盖原值，应使用独立副本。
- 本机 AutoShopH530User.chm T2026040201808 的工程转换对象为 Micro/WIN SMART LD 到 Easy。InoTouchPad 软件帮助 T2025070200106 记录变量 CSV 字段和长度。未发现可据此宣称支持 AP21 到汇川原生工程的一键转换接口。
