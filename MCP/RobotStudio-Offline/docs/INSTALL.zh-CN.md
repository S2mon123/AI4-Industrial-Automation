# 安装、配置和离线例子

完整复制 `MCP/RobotStudio-Offline`，保留平铺 `prebuilt/` 和 `bridge.json`。
需要 Windows x64、Python 3.12、.NET Framework 4.8、合法安装且版本匹配的 ABB 软件。
运行无需 pip 第三方包；构建另需 global.json 固定的 .NET SDK、net48 targeting pack 和
本机匹配 ABB SDK。不得从其他用户复制 ABB DLL、模型或授权文件填补缺失。

以下路径均为用户自行选择的占位符。模块、配置、工作站可以含中文和空格。
本候选 RW6 控制器系统目录必须采用可写 ASCII 本地路径；与工作站目录互不包含。

```powershell
Set-Location '<模块绝对目录>'
python start_mcp.py --call rs_environment
python scripts/configure.py --output '<私有配置绝对路径>'
# 上一行只预览，输出不含 IPC 凭据。首次安装默认只读。
& ./scripts/install.ps1 -SettingsPath '<私有配置绝对路径>' `
  -Workspace '<工作站绝对目录>' -RuntimeWorkspace '<ASCII控制器缓存绝对目录>'
$env:ENGIAXIS_RS_SETTINGS = '<私有配置绝对路径>'
python start_mcp.py --call rs_health
python -u start_mcp.py
```

安装会先检查所有权和环境，再写用户私有 ACL 配置及 031 的三个 Addins 文件。
若 ABB 安装目录受保护，需要用户为该目录提供正常安装写权限；脚本不提权、不改许可。
选择多个安装时必须显式指定 `-RobotStudioRoot '<安装根目录>'`；可传根目录、Bin 或 EXE。
无配置的 `rs_environment` 不加载 ABB、不扫描网络，安装缺失/不匹配会给出候选与错误。
旧版端口与新版首次自动端口分开。显式端口被占用时在配置写入前失败。

纯离线例子无需运行 RobotStudio、VC 或 Premium，也不表示 ABB 编译/仿真通过：

```powershell
python start_mcp.py --call rs_plan_text --args-file examples/plan-text.args.json
python start_mcp.py --call rs_capabilities
```

`rs_plan_text` 仅支持示例矢量字形 E、n、g、i、A、x、s。自定义通用点列可用
`examples/path-points.example.json` 的格式；它是坐标示例，未宣称任何机器人可达。
`pen_down` 只作为规划标注，不产生 I/O、接触信号或材料物理。通用仿真默认不绘制墨迹；
写字例子显式 `render_ink=true`，仅按实际 TCP 相对工件 Z 高度窗绘制附加几何。

原厂仿真需先明确启用写模式，再正常启动一个专用空白 RobotStudio 进程：

```powershell
& ./scripts/install.ps1 -SettingsPath $env:ENGIAXIS_RS_SETTINGS -AllowOfflineWrites
# 若已有专用测试进程，保存并正常退出后重开，使内存配置与新配置一致。
python start_mcp.py --call rs_health
python start_mcp.py --call rs_controller_catalog
python start_mcp.py --call rs_controller_create --args-file examples/controller-create.args.json
python scripts/native_acceptance.py --controller controllers/EAExample/EAExample
```

第一次 RobotWare 解包耗时较长，worker 上限 240 秒。输出目录必须不存在。
此验收脚本是明确的开发测试：会在新专用工作站添加 IRB6700-235/2.65、桌板、工具、
原生轨迹和 RAPID，验证、同步、运行、暂停恢复、断开与重新校验、实际采样和保存重开。
需要官方模型及精确 RW6.16.0025 介质。其尺寸是写字案例配置，通用工程需自行给出
机器人型号、工具/负载、工件坐标系、障碍物和路径，不能沿用案例作现场判断。

MCP 客户端使用绝对 Python/入口路径、`-u`、独立 stdio 进程，并在 env 中配置同一个
`ENGIAXIS_RS_SETTINGS`。不要将 IPC token 放进聊天、MCP 参数、Git 或日志分享。
原始站点、VC、Pack & Go、采样/事件和配置都留在私有工作区；源码包仅含自有代码。

回到只读：以相同参数运行安装并加 `-ReadOnly`，保存后正常重启专用进程。
卸载：保存项目并正常退出加载该候选的进程，再运行 `./scripts/uninstall.ps1`。
只移除 031 安装文件；保留私有配置/工作区和旧插件。若要清理数据，由用户先备份并
确认自己的路径，脚本不会递归删除工程。旧版仍保留；不要同时驱动两个版本的同一工作站。
