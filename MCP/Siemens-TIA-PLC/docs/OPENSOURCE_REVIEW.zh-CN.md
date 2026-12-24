# 西门子 Openness 开源对比与 2.3.0 改进

本轮核查基线为 AI4 提交 5dbef2e4aa3ddd507f80e33869259e8e73525dbb（PLC 2.2.0，29个原生工具+1个健康工具）。调查日期2026-12-24。外部项目的 README、工具数量及版本承诺是其自述，没有作为本项目的原厂实测证据。参考文件只作为资料。

## 来源与许可

| 参考项目 | 固定提交 / 许可证据 | 本轮采纳 |
|---|---|---|
| [heilingbrunner/tiaportal-mcp](https://github.com/heilingbrunner/tiaportal-mcp) | 93fad9f83f6e66650363beada306b6edf7c0a311；LICENSE.txt：MIT，Copyright 2025 J.Heilingbrunner | 参考 Portal.Sources.cs、Software/Portal.Software.Core.cs 和 CompileMessage/ResponseCompile 的接口组织：带依赖源码生成、实际落盘核对、编译消息的路径与层级。没有搬入其服务器或实现文件。 |
| [1748477582/tia-portal-openness-mcp](https://github.com/1748477582/tia-portal-openness-mcp) | 8e7ca425d5d257132ac8cd5ed9cbc318a7c340e2；LICENSE：MIT，Copyright2026 1748477582 | 参考其能力矩阵、磁盘验证、原始/汇总诊断与版本隔离思路。其232工具、多版本和Unified说明不计作本项目能力；未使用它附带的二进制或工程样本。其限制无界面写入的策略没有移植；本项目沿用已验证的无界面Openness入口。 |
| [siemens/tia-portal-openness-code-snippets](https://github.com/siemens/tia-portal-openness-code-snippets) | 4a8cc79d0666633e524e52f3335d99ff993f8830；LICENSE.md第2节为源代码MIT，另列对象代码条件；README以V20为例 | 学习ICompilable/Compile与导出后核对文件的官方用法，再以本机V21 PublicAPI文档和实际编译确认。其示例声明没有断言，不能作为我们的测试通过记录。未分发其软件、素材或厂商DLL。 |

新适配代码为本项目内实现，不是将某个开源服务器换名打包。来源提交、许可范围与未采纳项均保留；开源代码许可不替代客户本机TIA软件及Openness授权。未引入AGPL实现。Windows用户组、UAC及厂商访问控制未修改。

## 能力差异与落地

| 能力 | 本项目2.2.0 | 外部项目可借鉴内容 | 本轮2.3.0 |
|---|---|---|---|
| 从需求生成LAD、原生建工程、编译与导出回读 | 已有，继续保留 | 工程对象层级、原生回读 | 回归原有合成LAD；编译报告增加结构化字段，保留旧文本字段 |
| 直接编写SCL后新建离线工程 | 主要靠已有工程里的外部源导入或通用逻辑计划 | 外部源GenerateBlocksFromSource及工程生命周期 | 新增plc_build_scl_offline：新目录、新AP21、原厂生成与编译、保存关闭、独立进程新Portal重开、逐块导出文本核对 |
| 编译诊断 | 文本摘要丢失路径和层级；编译调用返回结果时可能没有isError | 状态、计数、对象路径、消息树 | 新增plc_compile_report；旧plc_compile/plc_compile_block出现真实错误也返回MCP失败。总错误数使用原厂顶层计数，不累加父子重复数 |
| 包含依赖的源码导出 | 单块生成文本，没有公开依赖选项或落盘摘要 | GenerateOptions.WithDependencies与磁盘确认 | 新增plc_export_source_bundle；新目录、非空、大小、SHA-256，依赖开/关均原生验证 |
| 构建复现 | 固定直接NuGet依赖，传递依赖未锁 | 固定构建与可追溯清单 | 增加packages.lock.json并启用RestoreLockedMode；MCP运行库保持2.2.0，PLC产品版本2.3.0 |
| 多版本运行路由 | V21主入口；V16单独旧实现 | 不同版本独立进程、接口差异矩阵 | 本轮没有启用V18/V20/V21.1，不按其他项目的描述承诺兼容 |
| UDT/库/硬件/工艺对象完整管理 | 有限导出及已有工程重建范围 | 按对象类别细分功能和验证 | 本轮没有补齐全库通用管理，另列后续项 |
| HMI | V21 Classic有限工具及既有离线副本路径 | Classic/Comfort/Unified分开验收、绑定和编辑证据 | 本轮只回归启动及既有合同，不宣称新增Unified、Runtime或实屏能力 |

不能用工具数量代替工程验收。新增三个工具后，PLC标准入口33项，其中原生32项。HMI仍7项，上位机仍9项。

## 本轮验证与限制

详见 [原生验收和复现](SCL_DIAGNOSTICS.zh-CN.md) 与 evidence/siemens-2.3.0.json。精确原厂环境为TIA Portal V21 2100.0.121.1、PublicAPI V21 net48、合成S7-1214C V4.2。SCL样例只有两个内部FC和函数依赖，不是完整湿度设备程序；实机运行、其他CPU/Build、FB/DB/OB全覆盖、库依赖闭包、Safety和运动未据此验证。

后续优先项：在现有授权离线样本中分别验证FB/DB/UDT和循环调用依赖；补大型工程的分页/差异摘要；对Classic HMI补控件、绑定和导出回读；取得对应版本安装和API后再做版本进程路由。本轮不添加现场连接、下载、强制或自动提权。


## 按版本和对象区分的状态

| 产品/对象 | 状态 | 证据或缺口 |
|---|---|---|
| TIA V21 Build2100.0.121.1 / PublicAPI21.0.0.0 / S7-1214C V4.2 / 两个SCL FC | 原生实测PASS | 新建、生成、软件编译、源导出、保存关闭、独立进程新Portal重开一致；12项输入拒绝；依赖开/关及编译错误 |
| 同一环境 / 原有LAD合成工程 | 原生回归PASS | 软件0错0警告；硬件0错1条保护级别未配置警告；变量和正文回读 |
| 同一环境 / 现有重建流程新增结构化报告字段 | 已实现，通用重建本轮未重跑 | 原有流程保留；不能把新增字段自动算作任意客户工程验收 |
| V21其他Build、其他CPU、FB/DB/UDT/OB全面覆盖 | NOT RUN | 本机小FC样例不构成通用兼容证明；现有API检查按程序集身份校验，不是全安装文件的精确Build指纹锁 |
| V18/V20/V21.1 | 未接入本主入口 | 外部项目有相关实现，不能直接并入一个V21进程或据其宣称支持 |
| V16旧目录 | 历史独立实现 | 本轮没有升级或原厂回归，不接入V21标准入口 |
| Classic HMI | 本轮仅协议和既有离线合同回归 | 不计新增画面/控件功能原生PASS |
| WinCC Unified、Safety、在线、运动、实机 | NOT RUN / 本轮不提供 | 无安装和独立原生证据，不扩充工具清单冒充完整支持 |
| 第二台无SDK电脑、宿主市场安装 | NOT RUN | 可运行候选源码包通过本机干净解包；尚未形成完整市场验收 |

本轮候选验收还发现一次原厂Portal远程对象失效，已保留FAIL并改成独立进程回读；SCL作业并发时显式拒绝。重新通过的具体包与未验证项以evidence为准，不将偶发失败抹去或自动重试掩盖。
