# PCSCHEMATIC V17 EngiAxis 独立候选插件 0.4.4

0.4.4新增受保护的位号文字版式编辑`name_text`：仅调整文字世界坐标、角度及字号，不允许改文字值。编辑前后分别读取原厂，核对电气关系、所有未选文字及字体、选中文字的实际保存值。生成的信号名称文字也支持。跨页引用IPCsReference位置只读，写入未验证可用，不作为工具能力开放。[0.4.4合同](docs/TEXT-LAYOUT-0.4.4.zh-CN.md)

0.4.3补强私有工作进程的Python临时目录缓存隔离，返回实际临时路径证据；原厂PDF默认在本任务卷的唯一ASCII子目录暂存并清理。新增仅用于非电气图形的显式`native-stroke-union-1`，按整数微米线段并集验证原厂自动合并/拆分，缺笔、新增笔画、非零Z或电气替代均拒绝。电气核验规则保持独立。[0.4.3合同](docs/RUNTIME-GRAPHICS-0.4.3.zh-CN.md)

0.4.2新增显式`verification_mode: native-net-paths-1`，用于多分支公共网络由原厂返回中间信号节点的情况。每一步必须有原厂端子/电缆关系行证据，节点必须明确属于同一声明网络；名称、坐标不会添加连接，跨网或未知节点拒绝。默认仍使用原来的精确直接关系规则。[路径核验合同](docs/NATIVE-PATHS-0.4.2.zh-CN.md)

0.4.1修正本机指定3RU1116目录的95/96与97/98符号功能倒置。只针对精确数据库、原库符号与替代库符号哈希，保留原始与替代双重来源；原厂库不改。构建和重新核验都检查实际NC/NO类型。详见 [0.4.1修正记录](docs/CONTACT-CORRECTION-0.4.1.zh-CN.md)。0.4.0的连接关系核验结果不能当作该目录的保护功能通过。

本轮唯一原厂基线：**PCSCHEMATIC Automation 17.0.2.56，32 位**。MCP/CLI 使用独立 Python 3.12 x64，数据库读取使用 Windows 自带 32 位 ADODB。没有新增全局 Python、COM 注册、系统 PATH、驱动或授权机制变更。其他版本前期调查不能算 V17 实测。

0.4.0 在保留0.3.0冻结成果的独立目录开发。新增原生文字、有限FILE/PIN电气视图与状态、同料号多符号分组、经原厂正/负例验证的端子跨页信号和显式交叉不连接。实际能力及限制见 [0.4.0合同](docs/DESIGN_CONTRACT-0.4.0.zh-CN.md)。桥接能力、声明连接核验和整站电气设计验收分别报告；64条声明连接原厂关系通过，并不代表整站安全与气缸案例已经完整通过。

## 可用能力

- 默认只读的工程索引、覆盖率/未知记录、符号库和真实组件数据库查询。
- 声明式原生绘图；电气计划使用稳定页面/设备/符号/引脚 ID、net_id 和 from/to。原厂实施与独立关系核验分开。
- 原厂单次文档捕获、真实端子/电缆引脚关系比较；独立旧快照核验明确不表示本次读取原厂。
- 元件库记录、数据库版本、全部关联符号、选中表示和制造商引脚绑定。拒绝伪造型号、料号及制造商脚号。
- 编辑新副本，核对坐标/旋转和原厂关系；连接元件移动/旋转、未验证的多符号设备更名会拒绝。
- 原厂 PDF、BOM/组件/端子/电缆 JSON/CSV。PDF 验证完整性和页数，并清理自有临时目录。
- 所有写操作使用统一不可重放任务协议、完整输入/运行时指纹、源快照、二次摘要核对和明确的未知结果状态。

边界：通用完整网表、任意跨页引用/显式连接点、任意符号状态、任意FILE宏、混合料号设备装配关系、采购数量、自动布柜和PLC同步仍未完整验证。已验证的是限定的端子/SGSIGNAL跨页通路、声明内部交叉和同料号全部已选表示分组。CPU primary及电源视图不等同完整宏展开；通信和可选视图仍为PARTIAL。请求未支持语义返回BLOCKED，缺少真实关系为PARTIAL，子状态不会因传输成功而提升为PASS。

## 安装与配置

1. 解压候选 ZIP 到 E 盘的新目录，核对 SHA256。`scripts/Install.ps1 -Python <Python3.12.exe>` 只创建模块内 `.venv`，按哈希锁从 wheelhouse 离线安装。
2. 用 `scripts/Initialize-Workspace.ps1 -Workspace <新工作区绝对路径>` 初始化空工作区。已有目录不覆盖。
3. 用 `.venv\Scripts\python.exe scripts/prepare_private_installation.py --source-exe <原厂V17程序> --destination <新的私有安装副本目录>` 创建拥有来源记录的原厂副本。整个复制过程不改原安装、不注册 COM、不改厂商二进制。需要足够空间；不从 patched/crack/keygen 目录启动。
4. 复制 examples/config.readonly.json 填入真实工作区、独立 runtime 和私有 executable；默认 allow_write=false、native_launch=false。原厂操作需显式 native_launch=true；写入还需 allow_write=true 和一次性工作区标记。所有路径由配置传入。
5. CLI：`.venv\Scripts\python.exe cli.py --config <配置.json> health`；MCP：`.venv\Scripts\python.exe -u start_mcp.py --config <配置.json>`。

缺少工作区/原厂时仍可初始化 MCP、列工具和取得诊断。选择原厂入口后先 health/discover，再 connect。只有进程/版本/安装和文档身份通过才可操作；已有用户 CAD 进程会得到 INSTANCE_CONFLICT，不能靠终止用户进程解除限制。

## 最小工作流

先读取 docs/TOOLS.json 的必填/可选参数。MCP 使用 `{"arguments":{...}}`，CLI 对同一操作用 `--args-file <UTF-8.json>`。未知参数拒绝，不静默忽略。

绘图：validate_plan → 审查 plan SHA-256、source_hashes 和绑定 → build。build 的参数为 filename、sha256、source_hashes、job_id。结果不仅要看 ok，还要看 result.state 和 topology_validation。原始电气图形线没有声明引脚对，因此最多 PARTIAL。

元件：database_schema → components_search → component_details → stage_component → validate_plan/build。选中一个有多个关联表示的元件时，状态可能为 PARTIAL，这是完整设备范围尚未覆盖，不表示原厂符号没有画出。

原厂核验：native_verify 使用工程摘要和意图摘要重新读取并比较；verify_snapshot 只核验已有捕获文件，不能冒充原厂新读取。编辑可附 intent_file/intent_sha256，先验证原拓扑，编辑后再核对新意图。缺少意图时仅报告已观察关系，不能给出完整电气 PASS。

任务 UNKNOWN 或超时后先查 job。旧 job_id 不能跨操作、换源或升级代码重放。代码在会话期间变化会拒绝原生命令，必须新开服务；磁盘源码变化不等于已运行进程自动升级。

PDF 临时目录可用 PCSCHEMATIC_BATCH_SCRATCH 指定到本地 ASCII、无空格的可写目录。本机使用 E 盘 TEMP，避免占用 C 盘。原厂默认嵌入字体会让多页 PDF 较大，不用第三方重绘替代。

## 文档与验收

详见 docs/DESIGN_CONTRACT-0.3.0.zh-CN.md、docs/HARDENING-0.3.0.zh-CN.md、对应版本验收报告和 evidence/。独立候选包不包含厂商程序、数据库、符号库、厂商手册或客户工程；这些仅保留在本机研究工作区。独立完整设计案例和正式 EngiAxis 宿主接入留待用户后续确认，不自动发布或上传。
# 0.5.0 本地排版修订候选说明

本目录为独立工作候选，尚未发布或同步正式宿主。新增原生图框/页数据、真实 PLC 单通道表示及名称对齐契约，详见 `docs/LAYOUT-CANDIDATE.md`。原有只读默认值、授权工作区、进程所有权、完整输入摘要和原厂关系回读检查继续适用。

绘图经验仍待用户审阅确认，尚未并入正式 Skill。用户提供的机床资料、厂商库、安装文件、数据库及私有案例不进入插件候选包。原生图纸排版改进不等同于设备选型、采购数量或现场电气安全验收完成。
