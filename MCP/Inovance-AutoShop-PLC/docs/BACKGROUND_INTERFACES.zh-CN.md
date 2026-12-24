# 后台原生接口研究与开发边界

用户要求 Computer Use 仅用于检查。插件不得使用隐藏窗口键鼠、UI Automation、菜单消息模拟实现导入、程序写入、画面制作或编译。目标是由后台接口生成厂商软件可重开且可编译的原生工程。

本轮新增本地 Help 检索和接口线索审计，返回 HTML 文件名、提取文本位置及原始文件 SHA-256。只读取显式指定目录中的 HTML，不执行文档脚本。设置 AUTOSHOP_HELP_ROOT、INOTOUCHPAD_HELP_ROOT 指向从本机 CHM 解包的 HTML。手册及索引内容不随插件分发。AUTOSHOP_ROOT、INOTOUCHPAD_ROOT 用于只读检查安装组件。组件存在不代表其接口可用于第三方工程编辑。

## 已查线索

- 本机 AutoShop V4.12.0.0、InoTouchPad 1.7.1.7-5。AutoShop 存在 APipe、InterfaceMgr、ProjectConvert，InoTouchPad 存在 ITPSDK、ItpInterfaceManager、ScriptModule。未找到配套头文件、IDL、类型库或正式工程编辑 SDK 说明。
- AutoShop Help 的 T2026040201808 记录 Micro/WIN SMART LD 到 Easy 的工程转换。InoTouchPad Help 的 T2025070200106 说明变量 CSV 导入，不能由此推导画面创建 API。T2025070200081 中 IOTSDKVersion 表示物联网 SDK 版本号。
- https://github.com/xianruiyang/AutoShopAgentInterface ，调研时 HEAD 为 ab2eee6932fdd3a60822f0cd686d00f421339805。仓库 LICENSE 标明 MIT，作者 xianruiyang。README 列出 workspace 导出/写回、变量和 POU 操作，编译分成 UI 命令和 simulator 后端。不能直接作为真实后台编译通过的依据。本轮未复制源码、未运行或打包其可执行文件。后续如引入代码需保留许可证并逐项检查实际实现。
- https://agentplc.com/plugins/plugin-8c19dc2e-dd96-4b69-a92e-9c0fda7757fb 商业插件页面宣称支持后台新建、整编和仿真，适配版本为 4.12.0.3。属于第三方能力声明，尚无可调用接口或源码证据。本轮未获取或分发商业插件。

## 仍需打通

AutoShop 工程结构及程序编辑的后台接口，整编诊断及退出机制。InoTouchPad 控件创建、属性、事件和变量绑定的工程接口。首次验证以合成工程进行保存、重开、修改及原生编译，最终才接湿度项目。当前离线模型、LiteST 草稿、HTML 预览均维持离线状态。该段为早期阶段状态；0.4.0 的无窗口编译结果见 docs/API_AUDIT.zh-CN.md 与 README.zh-CN.md，InoTouchPad 仍无后台控件写入能力。
