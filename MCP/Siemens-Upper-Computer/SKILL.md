---
name: siemens-upper-computer
description: Develop and diagnose Siemens-linked Windows upper-computer applications. Match WinForms controls to PLC signals, verify Modbus TCP register contracts, decode existing S7 input snapshots, and build an isolated project copy.
---

# 上位机开发和联调

先用 `upper_health` 确认配置有效，配置异常时只修复配置，不连接设备。新手从零开始时，先用 `upper_environment` 检查 Agent 实际使用的 Python、.NET SDK 和桌面运行时。随后用 `upper_new_winforms_starter` 在新目录创建模拟工程，按需启用 `compile_after_create`。基于生成的状态模型和界面，先实现用户要求的显示、报警和交互，再根据项目点表实现实际协议适配。验证有料、空闲、故障以及断线状态。最终提供可编辑的工程入口和编译结果。

1. 用 `upper_project_info` 确定实际发布 EXE 与对应开发工程。先阅读程序入口、读写服务、轮询周期、状态解码和界面绑定。发布文件相同能确认发布件身份；开发源码关联还要核对编译入口和功能。
2. 单独确认两条数据路径。Modbus 控制和状态读写按项目寄存器表和写入所有权走。`offset` 是 PDU 零基地址。直接 S7 输入字节按 I 区位号和极性解码。I 区地址和 Modbus 显示寄存器不能互换。
3. 修改界面前把显示控件、动作按钮、数据通道和信号列成绑定清单，用 `upper_check_bindings` 校验。对连续寄存器按组读取，读取失败或超时显示未知。连续刷新避免让不同采集时刻的数据被当作同一个输入快照。
4. 用 `upper_contract` 确认契约后，用 `upper_read_snapshot` 查选定的读组。只有已确认要联机时才配置实际 PLC。已有 S7 输入快照用 `upper_decode_s7_inputs` 解码；如需采集，原上位机或者已单独授权的现场工具负责读取。
5. 正常用独立目录构建和测试。插件的 `scripts/build_winforms.py` 可以使用平铺的 WinForms 源码和本地发布件依赖构建副本。先核对上位机的离线结果、界面绑定和故障状态，再安排现场验收。控件动作指令要核对执行顺序、反馈和复位条件。
6. 用 `upper_plan_writes` 预演已知的写入顺序。插件启动默认仅开放读取与离线校验。明确获准执行现场写入时，使用项目专用契约及显式写模式，逐条核对结果。写入回执丢失时记录未知并人工核对。

交付时提供修改文件、发布件、读写契约和测试结果。项目 IP、原始工程、生产点表、工艺名称和厂商授权件留在私有目录。
