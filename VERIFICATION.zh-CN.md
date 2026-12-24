# 2.2.0 接入验收记录 · 2026-12-12

改造基线 `5454ac158619126fb956feb686c61ba4521222c0`。Windows x64 10.0.26300.0，Python 3.12.7，TIA Portal V21 2100.0.121.1，PublicAPI V21 net48 21.0.0.0，构建机 .NET SDK 11.0.100。新虚拟环境按三份 requirements 合并安装，pip check 无冲突；mcp 1.27.1、pymodbus 3.11.3、pydantic 2.13.4、pydantic-settings 2.14.1、Pillow 13.0.0、anyio 4.16.0。三个源码目录分别隔离复制测试，未测试三台全新系统。记录不含现场资料、真实工程或本机绝对路径。

| 场景 | 结果 | 观测 |
|---|---|---|
| STD-01/03 | PASS | 非工程 cwd、中文空格路径、缺失/损坏 EXE、无效 TIA 路径、有效 API 动态装载。Python 入口默认 30 / 7 / 9 项。校验原生 29 / 6 项完整工具名及 schema。新环境列工具 1.38–2.98 秒；正常 EOF 0.09–0.20 秒（Python 入口）。 |
| STD-02 | PASS | 无法启动及模拟子进程不响应初始化，返回结构化错误并确认该 PID 退出。真实握手和调用的 stdout 逐行解析。未覆盖所有工程操作中途强制断电。 |
| PLC-01 | PASS | 禁止默认新建、create 改已有、同名错路径；含直接调用 C# 负例。离线布尔扫描、设计检查、新目录和重复输出拒绝、LAD 文本生成、V16 旧测试 15 项。 |
| PLC-02 | PASS（本机） | 统一入口调用 plc_lad_build_offline，真实 headless V21 从空白建工程，保存 AP21。软件 0 错误 0 警告，硬件 0 错误 1 警告：`DesignCPU does not contain a configured protection level`。回读 13 个变量，Main 为 LAD，规范化正文一致，导出 SHA-256 `49bf1b0052403b570c85a4de230d1a93a8cc670bb0380875a7fdcb5c64b6447c`。 |
| HMI-01 接口测试 | PASS | 未授权和错项目不导入；模拟编译失败保存 0 次、模拟成功仅保存副本 1 次。原始文件摘要不变。布局、绑定、缺失、过期、低质量检查通过。 |
| HMI-01 空白面板 | 预期拒绝 | 真实 V21 创建 Classic 面板、导入并导出 Home；桥接拒绝错误 XML。有效 XML 导入后编译出现 `A start screen has not been configured`，测试工具返回 2；失败副本已清理，原工程目录内容摘要不变。此场景仅覆盖未设置启动画面的失败保护。 |
| HMI-02 原生成功路径 | PASS（本机） | 在另一个已配置启动画面的离线测试工程中指定 WinCC 软件名，导入最小合成画面，编译 0 错误、3 警告，成功保存独立副本。重开副本回读确认目标画面数 4 → 5，另一目标保持 3；原工程目录文件摘要未变。警告涉及动画缺少变量、字体字形和文本列表翻译。未测试 Runtime 或实屏。测试工程不随仓库发布。 |
| UPPER | PASS | 直接入口、无配置只读、错误配置只提供诊断、CLI 优先、模拟模板创建，WinForms Release 编译 0 错误 0 警告；真实 MCP 与本机 Modbus 回环读写、握手、超时未知不重发。 |
| 契约与兼容 | PASS | 三端示例契约一致；分别故意篡改时均被拒绝。独立兼容 ZIP 解压后按清单入口初始化并列出 30 / 7 / 9 项；未在 Codex 市场安装。 |
| 外部验收 | 未验证 | 未在卸载 SDK 的新电脑实测，未连接现场设备。EngiAxis 私有仓、五端、授权流程、市场与 Suite UI 由接入方验收。 |

复核：协议探活、超时子进程退出、三端点表及反例、离线扫描、HMI 预览和 Modbus 回环均通过。Python 入口列工具 1.05–1.41 秒，EOF 0.08–0.11 秒。

## 复现

从整仓根目录运行，`python` 代表已安装对应依赖的 Python 3.12。可不设置 `SIEMENS_TIA_V21_ROOT` 做无软件探活；原生测试需要此变量和本地授权。`tests/probe.py` 只在临时目录替换测试副本中的 EXE。独立拉取单模块时仅运行它的 probe 和对应本地测试。

```powershell
$p = 'MCP/Siemens-TIA-PLC'
$h = 'MCP/Siemens-TIA-HMI'
$u = 'MCP/Siemens-Upper-Computer'
python -m pip install -r "$p/requirements.txt" -r "$h/requirements.txt" -r "$u/requirements.txt"
python -m pip check
python "$p/tests/probe.py"
python "$h/tests/probe.py"
python "$u/tests/probe.py"
python tools/faults.py
python "$p/scripts/check_demo_contract.py" $p $h $u
python "$p/tests/test_demo_contract.py" $p $h $u
python "$p/scripts/test_demo_scan.py"
dotnet run --project "$p/tests/render" -- "$p/examples/v21-lad/offline-example.json"
python "$h/tests/test_demo_screen.py"
dotnet run --project "$h/tests/interface"
python "$u/tests/smoke.py"
python "$u/tests/demo_loopback.py"
dotnet build "$u/examples/winforms-starter/UpperComputerStarter.csproj" -c Release
```

V16 旧后端需另装 `src/v16/requirements.txt` 后执行 `python -m unittest discover -s "$p/src/v16"`，不随 V21 部署。用于编译测试项目的开发机需安装相应 SDK 与目标包。

## 真实 V21 离线复测（仅合成工程）

```powershell
$env:SIEMENS_TIA_V21_ROOT = 'C:\path\to\Portal V21'
python tools/native.py
dotnet run --project MCP/Siemens-TIA-HMI/tests/native -c Release
```

最后一条是开发机测试夹具，输出独立临时目录和 `ClassicTest.ap21`。用 V21 在这个测试项目中选择面板 Panel → 运行系统设置 → 常规，指定启动画面 Home，保存并关闭测试工程。然后执行 `python tools/native.py --hmi-fixture "<输出的 IA-HMI-… 目录>"`。第一次导入无效 XML 必须失败；第二次用真实导出的画面覆盖测试副本，检查编译、返回工程路径和原始目录摘要。脚本退出码 2 代表未配置启动画面，0 才代表通过。不能把模拟测试的结果当作本项通过。

## 发布维护者重建预编译资产

客户运行无需此步。构建机需要已安装 V21、net48 目标支持、SDK、NuGet 依赖和 Python MCP 依赖。运行 `& ./MCP/Siemens-TIA-PLC/scripts/build.ps1`、`& ./MCP/Siemens-TIA-HMI/scripts/build.ps1`，然后 `python tools/package.py`。脚本核对 NuGet 资产原始字节、许可证和工具数量，生成本机桥接、依赖、NOTICE、工具契约与 SHA-256。核对并同步 catalog.json 的版本及 EXE 摘要后重新执行探活与 `tools/bundle.py`。SHA-256 用于核对包内一致性，不是数字签名。更新重复的独立入口或探活脚本时须同步，打包器检查一致性。保持 prebuilt 字节和 tools.json 的 LF，不添加 PDB、Siemens DLL 或客户数据。

## 2.3.0 PLC候选 · 开源对比后增补

原2.2.0验收保留。新增SCL、依赖导出和编译诊断的边界与实测，见 [本轮记录](MCP/Siemens-TIA-PLC/docs/SCL_DIAGNOSTICS.zh-CN.md) 和其evidence文件；不能将本轮结论扩大到HMI原生新功能、其他TIA版本或实机。

本轮最终：PLC 33工具、HMI7、上位机9的协议与退出检查通过；SCL包内原厂正反例、独立进程重开、12项输入拒绝、依赖导出开/关、结构化和旧编译错误、SCL并发拒绝通过；原LAD原厂回归软件0错0警告、硬件0错1警告。保留过渡候选的原厂回读异常记录，后续版本及市场验收仍未进行。
