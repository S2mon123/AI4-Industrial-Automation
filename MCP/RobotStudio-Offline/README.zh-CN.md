# RobotStudio 离线模块 0.3.1 候选版

按 EngiAxis IA 独立子目录组织：`start_mcp.py`、`tools.json`、`bridge.json`、
`SKILL.md`、`requirements.txt`、`icon.svg` 和 `prebuilt/`。运行仅用 Python 3.12
标准库，开发工具依赖单独锁于 `uv.lock`。

要求 Windows x64、RobotStudio 2025.3 / 25.3.11371.0、net48、匹配 RobotWare/
原厂模型，以及合法有效 ABB 运行授权。Station API 需要适用 Premium 权限；
试用/教育许可须满足 ABB 明确允许的用途、期限和资格。商业使用须有相应授权。
界面/API 显示有效只证明技术状态，不证明授权来源、商业权利或再分发权。

```powershell
Set-Location '<模块绝对目录>'
python start_mcp.py --call rs_environment
# 探测唯一匹配安装；也可显式传 -RobotStudioRoot '<ABB安装根目录>'。
& ./scripts/install.ps1
python -u ./start_mcp.py
```

安装需正常 Addins 写权限，只写本模块命名的三个文件。安装冲突先检查所有权，
失败恢复已有候选文件。配置/IPC 凭据保存在仅当前用户可读的本地配置，不提交 Git。
默认首次安装自动分配回环端口；重复安装保留端口/凭据。默认只读，离线写入需明确
传 `-AllowOfflineWrites` 并重启专用测试进程。可指定 `-Workspace`、`-RuntimeWorkspace`、
`-Port` 和 `-SettingsPath`。外置配置由 `ENGIAXIS_RS_SETTINGS` 指向同一个文件。
工作站允许中文路径；本机 RW6 拒绝中文系统目录，因此控制器资源单独存于 ASCII
本地目录，默认按用户和模块隔离，无需驱动器根目录写权限。两个工作区独立且均拒绝
穿越/reparse point。安装名带 031，与旧版文件分开；同时仅启用一个原厂仿真实例。
卸载前正常关闭加载候选 DLL 的
RobotStudio，运行 `scripts/uninstall.ps1 -RobotStudioRoot ...`；保留工程、凭据及其他插件。

仅接入插件生成、固定身份、127.0.0.1 且 PC SDK 明确识别 IsVirtual 的控制器。
不扫描网络，不连接实体设备。已有用户活动工程不接管。流程为新建工作站/独立 VC →
模型/工具/工件 → 原生路径 → 验证 → RAPID 同步/回读 → 仿真和实际 TCP 采样。
运行中禁止改场景。停止、状态、断开和请求结果查询不受普通变更配额限制。超时先对账，
不得自动重试运动写操作。MCP 与 CLI 共用服务；CLI 推荐 `--args-file`。

碰撞结果只覆盖显式障碍物和离散插补采样，不作连续碰撞、自碰撞、接触力/材料物理
认证。全程原生 TCP Trace 与额外实际采样笔迹分别记录。新旧版本及独立 MCP 与实际
Suite 桌面宿主的验收状态分别记录，不从一个总体 PASS 推导所有工具已实测。

源码包不含原厂工程、Pack & Go、控制器备份、ABB 软件、模型、许可证或密钥。
47 个工具的实测覆盖并不相同。0.3.0 历史记录另存，不能将旧证据当作新版已验收。
完整步骤见 [安装与离线例子](docs/INSTALL.zh-CN.md)、[兼容矩阵](docs/COMPATIBILITY.zh-CN.md)、
[故障恢复](docs/TROUBLESHOOTING.zh-CN.md) 与 [验证边界](docs/VERIFICATION.md)。
