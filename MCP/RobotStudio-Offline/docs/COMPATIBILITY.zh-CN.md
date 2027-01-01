# 兼容与授权矩阵

PASS 表示所述范围实测；PARTIAL 表示部分链路通过；NOT RUN 为未执行；BLOCKED 为缺少
外部前置；FAIL 为已执行但未满足预期。历史 0.3.0 证据独立保存，不自动迁移为新版 PASS。

| 组合/功能 | 类别 | 本候选范围与限制 |
|---|---|---|
| Windows 本机 x64 / Python 3.12 / net48 / RS 2025.3 Build 25.3.11371.0 / RW6.16.0025 / IRB6700-235/2.65 | 本机原厂验收 | 以 references/verification.json 中本候选二进制摘要、逐工具状态和采样计数为准 |
| 中文模块/外置配置/工作站，ASCII 控制器缓存 | 本机实际入口 | 已用该组合加载 Add-In；不表示 RW6 支持中文系统目录 |
| 其他磁盘/路径下的安装脚本 | 文件系统夹具 | 版本元数据临时副本、权限/所有权/回滚测试；不是另一个真实 ABB 安装验收 |
| Python 标准库离线规划、CLI/MCP | 离线实测 | 无 ABB 加载；不能当作原厂执行证据 |
| 2025.3 API、SDK/ABI | 文档/API 明确及本机编译 | 精确 Build，net48/x64；SDK 不匹配即禁用原厂加载 |
| 其他 2025 Build、其他 RW6/RW7、其他机器人、CAD 转换器 | 预计/未经验证 | NOT RUN；不以版本号更高推定通过；本候选原厂版本闸门不自动放行 |
| 2026.1 / .NET 10 | 明确不支持 | ABB 已改变运行时与控制器 API 类型，需要独立移植与重新验收 |
| 第二台机器、清洁正版 ABB 安装 | 尚缺环境 | NOT RUN；本机临时目录测试不能代替跨机清洁安装 |
| Suite 实际桌面宿主登记、完整分发加载 | 尚缺宿主验收 | NOT RUN；只验证独立 MCP 和锁定 Suite 的实际完整性函数，不改宿主注册 |
| 实体控制器、网络发现、现场下载、物理运动 | 明确不支持 | 仅固定系统身份、原厂 IsVirtual 且 loopback 的专用本地 VC |
| 外部轴/移动基座、多 TCP/WObj、联动/力控、连续或自碰撞认证、材料物理 | 明确不支持当前采样链路 | 拒绝超出固定六轴/单工具工件/静态工件范围的运行验证；未实现完整工艺仿真 |

授权按功能区分：离线点列/草案、静态配置探测不使用 ABB 原厂运行时；开发/编译可按
ABB SDK 设计期条款进行。此模块的原厂 Station Add-In 引用了
`ABB.Robotics.RobotStudio.dll`，运行须有适用 RobotStudio Premium 权限。
VC 创建还需合法安装的匹配 RobotWare/原厂介质及其适用许可，不能单靠 Premium 标签
推导所有 RobotWare 选项可用。合法试用/教育授权须由 ABB 明确允许相应用途、期限和资格；
商业使用须有相应商业权利。界面、日志或 IsValid 技术观察均不证明许可证来源与再分发权。
候选不激活、不修改或绕过原厂授权，也不向用户提供 ABB 软件/密钥/许可证。

依据：[ABB 2025.3 发布说明](https://developercenter.robotstudio.com/api/robotstudio/articles/releases/robotstudio-sdk-2025-3.html)
明确本候选 Build；[SDK 安装/授权说明](https://developercenter.robotstudio.com/api/robotstudio/articles/Introduction/Installation.html)
区分设计期与引用核心程序集的运行授权。该安装网页已更新到 2026，不能把其新版
系统要求移植成 2025 要求；[2026.1 发布说明](https://developercenter.robotstudio.com/api/robotstudio/articles/releases/robotstudio-sdk-2026-1.html)
明确 .NET 10 迁移和旧 Add-In 不兼容。
