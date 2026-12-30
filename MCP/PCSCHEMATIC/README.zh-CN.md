# PCSCHEMATIC Automation V17 · MCP/CLI候选0.6.6

以原厂 Automation17.0.2.56 x86 / 类型库2.6、Python3.12x64为实测基线。46个MCP/CLI工具共用受保护核心，默认只读。支持原厂库绑定、原生可编辑PRO、声明路径/隔离核对、保存重开、原厂PDF/清单/公式报表、单电控弹簧复位5/2组合及关联机械包络。范围见[公开验收摘要](docs/PUBLIC_ACCEPTANCE-0.6.6.md)。

## 源码安装

完整子目录是安装单位。`requirements.txt`提供仓库安装入口的精确版本；`requirements.lock`保留严格哈希。大依赖缓存不进Git。

```powershell
.\scripts\Install.ps1 -Python '<Python3.12 x64的python.exe>'
.\.venv\Scripts\python.exe -B scripts\prepare_private_installation.py --source-exe '<原厂V17的PCsELcad.exe>' --destination '<新的任务私有原厂副本目录>'
.\scripts\Configure.ps1 -Executable '<私有副本的PCsELcad.exe>' -Workspace '<新的隔离工作区>' -EnableNativeLaunch
```

安装脚本只创建本模块`.venv`并按哈希锁下载/安装，不改全局Python、PATH或共享配置。离线环境先用`Prepare-Wheelhouse.ps1 -Python <解释器> -Destination <新的外部缓存>`准备完整缓存，再执行`Install.ps1 -Python <解释器> -Wheelhouse <缓存> -Offline`。仓库管理器也可在隔离3.12环境运行`pip install -r requirements.txt`。

默认只读。授权离线绘图时，在首次Configure增加`-AllowWrite`；现有配置不覆盖。原厂安装、工作区和缓存目录必须分离。原有CAD实例会受保护，插件不会自动杀用户进程、注册COM或改授权。

正常MCP入口为`scripts/mcp_entry.py`，支持显式`--config`、`PCSCHEMATIC_CONFIG`或模块私有`local.json`。CLI为`cli.py --config <绝对配置> <操作> --args-file <JSON>`，操作名去掉`pcschematic_`前缀。MCP参数包为`{arguments:{...}}`。`health`保持被动，`connect`才验证原厂连接。

## 检查、复现和卸载

```powershell
.\.venv\Scripts\python.exe -B scripts\verify_package.py
.\.venv\Scripts\python.exe -B scripts\check_integration.py
.\.venv\Scripts\python.exe -B scripts\reproduce_completion.py --config '<local.json绝对路径>'
```

复现从空白工程经公开CLI创建原厂线圈身份、5/2气路、机械页、原厂部件表和PDF。实际教学库记录缺失会明确部分完成，不能伪造。这是接口样例，不是完整PLC施工工位。检查子状态，`ok:true`不等于所有原厂项目通过。`Uninstall.ps1`仅删除本模块私有环境，保留工程与证据。

报表DLL是本项目原创代码，放在`native-module/prebuilt`，随源码/构建摘要/运行库许可和复编译脚本交付。它通过V17原厂ExecuteModule执行固定UpdateLists调用，核对随机标记、进程和当前工程，最后由外层保存重开核对真实填充字段。没有任意DLL/脚本接口、MIF菜单安装或COM登记变更。

原生气路连接不等于压力/流量/阀态仿真；机械包络不等于已选柜体、孔位、型材、散热和安装净距。采购/包装/附件数量及未知现场条件保留未知；全部厂家宏和远端库也不由本地例子扩大为完整支持。

源码已提供集成契约，正式Suite软件/source-profile登记、宿主安装/挂载/发行由维护者评审，独立MCP通过不代替正式接入。图纸经验仍等用户视觉审阅后整理；当前Skill只收录技术用法与边界。原厂资源、用户工程、授权和本机诊断不随源码交付。
