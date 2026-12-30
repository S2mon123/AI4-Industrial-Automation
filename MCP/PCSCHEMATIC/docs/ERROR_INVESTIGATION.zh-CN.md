# V17 弹窗、PDF 和保存问题排查记录

本记录仅涉及本任务自行启动的原厂进程、一次性工作区及只读诊断。不使用 Computer Use、鼠标键盘模拟、点击确认、COM 重新注册、全局 PATH 修改或授权机制修改。时间以本机记录为准，详细请求顺序见 runtime/operations.jsonl 和 evidence 中的结果。

## 1. 原厂启动弹窗：OLE DB Root Enumerator

2026-12-27 的 PDF 批处理复现中，拥有进程 35392 的标准错误框完整可访问文本为：

> 找不到指定的模块。, ClassID: {C8B522D0-5CF3-11CE-ADE5-00AA0044773D}

通过只读 Windows 可访问性属性提取文字，没有执行任何控件操作。此 CLSID 在本机 32 位注册视图中对应 Microsoft OLE DB Root Enumerator / MSDAENUM.1，InprocServer32 指向现有的 Windows oledb32.dll。文件签名有效，直接 LoadLibrary 成功；独立 32 位 PowerShell 的 COM CreateInstance 仍报 0x8007007E。因此不能把它描述为 exe 不存在、PDF 打印机不存在或 GBK stdout 编码问题。

**进一步对照确认：本任务宿主继承环境缺失 CommonProgramFiles。** 先前进度中“它指向 64 位目录”的说法过于具体，已更正。evidence/oledb-environment-matrix.json 保存四组真实独立进程结果：

| 子进程环境 | OLE DB Root Enumerator 创建 |
|---|---|
| 原始继承环境 | FAIL，0x8007007E |
| 只补正确的 32 位 CommonProgramFiles | PASS |
| 只补 32 位 ProgramFiles | FAIL |
| 两项都按 32 位系统注册信息补齐 | PASS |

修复在 pcsbridge/environment.py 中实现：从 Windows 的 32 位只读注册视图读取 ProgramFilesDir / CommonFilesDir，只在 Popen 的子进程环境副本中填入正确值。未改系统环境、PATH、注册表、厂商 DLL 或厂商 exe。64 位目标保留原环境。原厂进程退出即不再保留这项环境调整。

## 2. PDF 错误：输出目录的引号

OLE DB 修复后，原厂能进入并加载工程，随后复现另一个名为“PDF 错误”的原厂消息框。该框正文是旧版 VCL 的非窗口文本，标准可访问性树未返回完整正文；本报告只记录确认取得的标题，不伪称已提取全部正文。

在相同原厂 exe、相同 PRO 和可读写的 E 盘上做对照：带引号的 FILESAVEAS 输出目录触发“PDF 错误”，去掉引号并使用纯 ASCII、无空格的绝对目录后原厂实际创建 PDF。原厂手册 ELMAN_UK.pdf 第 1375-1377 页示例也使用不带引号的 FILESAVEAS 路径参数。

修复：在用户可配置的 PCSCHEMATIC_BATCH_SCRATCH 或当前临时目录下创建本任务专用 ASCII 子目录，把输入副本命名为 project.pro，用无引号命令导出，再把原厂生成的 PDF 原字节复制到中文交付目录。若临时目录含非 ASCII 字符或空格，返回明确错误，要求配置合适的临时根目录；不创建全局别名或盘符映射。

原厂正在写 PDF 时会独占文件。早期探针把短暂的 PermissionError 当终止错误，提前清理了自己的进程，得到过不完整 PDF；已修为在限时内继续等待，只接受 %PDF- 开头且以 %%EOF 结束的完整文件。正式验收还用独立 PDF 阅读器检查页数并渲染检查图纸。

## 3. V17 编辑后 Save 没有写入

对现有工程的某些 COM 属性赋值不会一致地把文档标记为未保存，直接 Save 曾得到与源字节相同的输出。修复为只在新输出副本上设置 Saved=False 并 SaveAs，然后关闭重开核对中文页名、设备名称、型号和料号。任一读回不符即 READBACK_MISMATCH；不能仅依据 COM 调用未抛错就报告保存成功。

## 4. 回归结果

- 实际 MCP：新建 PRO、两端子及真实电气关系、关闭重开、中文页名/位号编辑、BOM/元件/端子/电缆 JSON 和 CSV、原厂 PDF：PASS。
- 原厂电机示例：经原厂模板接口生成新的 V17 PRO，14 页关闭重开；28 项元件、28 项原厂零件列表条目、12 项端子、12 项电缆；原厂 PDF 14 页：PASS。清单数量列仍不编造采购数量。
- 原厂 PDF 功率页、控制页已渲染检查。原厂默认嵌入字体使 14 页 PDF 约 115 MB；未用第三方重绘替代原厂 PDF。
- 实际 CLI 故障恢复：1 秒超时使私有桥接停止，Windows job 清理自己的 CAD 进程；随后重新连接成功：PASS。
- E 盘的 exFAT 不支持硬链接，相关真实硬链接测试跳过并明确说明；这一文件系统能力不等于磁盘断连。上述修复前后对照均能读取同一输入并写入 E 盘，未发现本轮复现由磁盘 I/O 失败引起的证据；不能据此推断过去从未松动或掉线。

## 证据入口

evidence/oledb-environment-matrix.json、mcp-acceptance.json、vendor-motor-mcp.json、pdf-validation.json、vendor-pdf-validation.json、recovery-cli.json、noninterference.json，以及对应 workspace/outputs/ 的原生工程和导出文件。
