> 0.12.1当前状态：原生后台执行BLOCKED，等待独立安全与厂商准入评估。以下0.12.0及更早原厂记录为历史证据，不是本候选可执行能力。见MAINTAINER_REVIEW_0.12.1.zh-CN.md。

# 接口核查

本机 AutoShopH530User.chm 的 T2025092301459、1460 描述编译后变量表导出和 InoTouchPad 导入，T2025111800053 描述双文件。T2025092300980 提示升级可能影响自动分配地址。H530 帮助中 LabelConfig.xml 涉及公开变量，未将它视作相同接口。

本机 H5U 临时工程实测全局变量 DemoReady，默认私有 BOOL，F7 全部编译显示 0 错误、37 步、程序总行数 0。右键导出 HMI 监控变量表成功。两份表均 13 列，连接为空，地址格式含空格，数据行都在第 19 行。普通版 GB2312 兼容逗号 CSV，新版 UTF-16LE BOM 制表符。头部 GUID 位置不同。代码按列名解码，保留原值，不解释为 Modbus。编译目录内的变量表.csv 和 VarNameAndAddr.csv 属于其他格式，未用作 HMI 导出。

在 0.2.x 阶段未验证有受支持的工程 SDK、无人编译 CLI、原生仿真接口或 InoTouchPad 工程编辑 API；当时未调用原厂 DLL，不解析 hcp、hcpp、fe。0.4.0 开发中新增了受版本约束的无窗口编译路径，见下。

## 2026-12-19 后台编译入口复核

- 解包并检索本机 AutoShopH530User.chm 的 713 个主题：官方帮助只描述界面中的“全部编译”操作（例如 T2025092300941 的编程与编译），未发现命令行/后台编译或工程 SDK 契约。未发现不等于绝对不存在，但不能据其他操作的 UI 文档推断后台 API。
- 本机 AutoShopAgentInterface 0.8.154 的文档明确 `build compile` 等命令的 compile/down/updown 是 simulator 后端产物，不等同于原厂编译器；`ui compile` 通过窗口句柄发送 `WM_COMMAND`（如 Ctrl+F7/F7）。本插件没有调用这些 UI 路径。
- 检索到公开 MIT 实现 jkdodin2003/inovance-autoshop-mcp（本次取 main 提交 `3a2fea780faef81c3065e3dcce3e8c7397d7f9cb`）。其 worker 在不显示窗口的独立 x86 进程中加载本机授权安装的 InterfaceMgr/STCompiler/H530Converter 等原厂 DLL，通过未公开内部接口执行 H530 编译。它不是汇川官方 SDK，也不是公开受支持的自动化契约。
- 本机 AutoShop 4.12.0.0 上实测：以 `autoshop-4.12.0.0-h530-local-1` 配置文件核对 12 个原厂文件的大小与 SHA-256；对插件生成的 H5U 湿度副本无窗口编译，0 错误、0 警告，生成非空 Output.prg（252 字节）和 userprog.prg（882 字节），独立进程重开工程结构正常。缺符号与 REAL→INT 隐式赋值负例均返回原厂诊断并失败，修正后通过。
- 该路径仍属版本绑定的社区互操作方案：worker 在插件内以 MIT 源码和自执行文件提供，不附带原厂 DLL、手册、安装器或客户工程；不承诺跨版本。商业发布前需核对 AutoShop 许可条款并按目标版本重新生成/核验 profile。未开发下载、运行、在线修改或受保护工程处理。
