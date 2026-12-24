# SCL、依赖导出和编译诊断（2.3.0候选）

先调用plc_bridge_health。原生功能要求合法的本机TIA V21、Openness访问、Windows x64及.NET Framework4.8。只读健康检查不会确认已选工程或访问授权。客户运行不需要.NET SDK；开发测试夹具才需要。

## 新建SCL离线工程

设置SIEMENS_PLC_MODE=create，将UTF-8 `.scl` 源文件绝对路径传给plc_build_scl_offline(sourcePath, outputDirectory)。源路径及输出仅接受盘符完整的本机绝对路径，拒绝C:相对路径、根相对路径和UNC；输出必须是尚不存在的目录；源文件不能为空且不超过1MiB；源和输出祖先中的重解析点拒绝。源码作为PLC数据编译，不作为主机脚本执行。

仓库合成输入为examples/scl-offline/humidity.scl。工具在新的S7-1214C V4.2目标中原厂生成程序块、编译、逐块导出源码、保存并关闭，然后在独立原生子进程中启动无界面的Portal重新打开AP21再导出比较，报告同时记录创建与回读进程号。只有全部通过，才返回saved/nativeCompile/savedReopened。完整报告在输出report.json，原生工程位于project/SclOffline/SclOffline.ap21。没有自动打开用户既有工程或连接设备。

只验证了示例两个内部FC及其依赖。生成返回了块、编译错误数为0、保存后源码一致，共同构成验收；空白工程0错误不算。输入错误时保留report.json、原厂消息和阶段，返回MCP错误；原厂创建工程本身可能已产生空白AP21，不应把失败目录当成果。

## 编译和依赖源码

plc_compile_report(blockPath可选, softwarePath可选)作用于已打开、被SIEMENS_PLC_TEST_PROJECT精确选中的离线测试工程；须SIEMENS_PLC_MODE=write。它不保存、不下载。报告保留原厂状态、顶层错误/警告数、每条消息的路径、状态、父序号和深度。消息达到10000条或深度超过64会显式标truncated。新建流程的report.json也保留此结构。旧plc_compile和plc_compile_block保持文本成功结果；错误数非零或状态Error时标准MCP入口返回isError=true、status=COMPILE_FAILED，仍保留原始诊断正文。

plc_export_source_bundle(blockPath, outputDirectory, withDependencies, softwarePath可选)只接受SCL块的确切路径，在新目录导出source.scl。必须核对有非空文件，再返回大小与SHA-256。withDependencies使用官方GenerateOptions；工具不宣称任意库/受保护块依赖都能完整闭包，dependencyClosureVerified保持false。本机两个FC的测试分别确认单块导出只含调用者，带依赖导出同时含调用者和被调用函数的定义。其他语言应使用已有XML或SIMATIC SD导出路径。

## 开发者复现

以下操作仅针对合成离线样本，结果写新目录，不需要Computer Use或设备。

```powershell
python tests/native_build_scl.py --out <新的SCL验收目录>
```

设置SIEMENS_TIA_V21_ROOT后，脚本由真实MCP入口跑正例和故意未定义变量的负例。正例保存关闭并在新Portal重开；负例必须有真实原厂错误。

新工具对已打开工程的测试使用源码自带的合成会话夹具。先按scripts/build.ps1的同一TiaRoot构建tests/native/SyntheticSession.csproj到runtime/fixture，再运行：

```powershell
python tests/native_scl.py --fixture <上一步>/positive/report.json --out <新的诊断与导出验收目录>
```

夹具只接受SclOffline.ap21、构建标记、报告和两块合成函数；通过官方Openness打开该工程。它在内存中准备一个故意错误的FC，实际MCP入口分别验证结构化编译失败、旧编译工具失败标记、导出依赖开/关、重复目录/错误语言拒绝和只读模式拒绝。夹具不是插件新增的通用工程打开工具，也不要求用户手动建图代替验收。

源码可运行的核心检查：tests/probe.py、scripts/test_demo_scan.py、三端契约测试、tools/faults.py。原有tools/native.py仍用于真实LAD离线回归。所有原生验收仅覆盖记录中的版本与样例；没有实机或完整宿主市场安装结论。

重建时packages.lock.json锁定本次NuGet解析，build.ps1使用RestoreLockedMode；变更直接或传递依赖须显式更新锁后重新核对许可、预编译资产、工具契约和SHA-256。Python依赖仍按现有requirements安装，本轮没有声称完整Python传递依赖锁定。

新增输入保护验收脚本：`python tests/native_input_guards.py --out <新的目录>`。12项真实MCP调用验证缺失/空/非法UTF-8/大文件/扩展名/相对路径/现存输出和只读模式拒绝，不以模拟实现替代；现存目录哨兵内容不变。


候选RC2曾在同一个worker先关闭再创建第二个Portal时，出现原厂远程对象失效，保存后的回读未完成。该失败保留，不能算通过；Windows应用日志未给出可确定根因的条目。RC3将回读移到独立进程，避免复用同一worker的Portal代理，并为SCL新建作业增加本机会话命名互斥量。并发第二次SCL调用显式拒绝，不创建输出、不排队、不自动重试。这个互斥量只覆盖新SCL流程；其他工具和其他软件仍应按各自约束使用。


## 本轮最终结果

最终RC3中文/空格路径干净解包后，以隔离Python环境从包内MCP入口跑SCL正反例PASS。正例原厂生成两个FC、软件0错误，保存后由不同PID的原生进程重新打开，两个源正文一致；负例真实编译错误，MCP返回失败。第二个MCP并发SCL请求被拒绝且没有输出目录。顺序复测12项输入拒绝、依赖开关、重复导出拒绝、LAD错误语言拒绝、编译结构化错误、旧工具诊断正文及只读拒绝均PASS。

原有LAD原厂回归软件0错误0警告、硬件0错误1条保护级别未配置警告，变量和正文回读符合计划。三个模块协议/EOF均PASS；HMI绑定检查、三端契约反例、旧V16离线15项、停滞子进程清理检查均通过，但这些不作为其他TIA版本或HMI新原生功能的证据。RC2的Portal远程对象失败与一次验收脚本误要求旧文本包含块名的失败都保留；后者实际原厂文本只有MissingProof变量，已改为核对这条真实诊断。

原厂精确版本V21 2100.0.121.1，PublicAPI21.0.0.0；开发机SDK11.0.100用于构建，运行桥接仍为.NET Framework4.8。相应结果和预编译SHA见[evidence/siemens-2.3.0.json](evidence/siemens-2.3.0.json)。没有第二台无SDK电脑、完整市场宿主或现场验证；原厂偶发退出的底层根因仍未确定，独立进程和串行防护只证明本轮验收结果，不能保证所有工程或环境不会失败。
