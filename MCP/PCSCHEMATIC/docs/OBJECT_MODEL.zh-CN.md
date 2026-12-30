# V17 工程对象和接口证据

本机 `PCsELcad.tlb` 的库说明为 PC-SCHEMATIC Automation Library (v17)。`evidence/v17-typelib.json` 和 `connection-types.json` 保存实际发现的成员、参数和枚举。在线官方 API Reference 1.18 是较新的参考资料；仅以该资料出现的方法不能断言 V17 可用，必须在本机类型库发现并实际调用。

| 对象 | 关系及单位 | 本轮工具 |
|---|---|---|
| Application | 通过相邻类型库 Application coclass 建立私有实例；Preferences.Folders(-1) 验证安装目录 | connect、discover |
| Documents / Document | Documents.Open/Add；FullName 验证绝对路径，WindowHandle 校验拥有进程；SaveAs、Close(False,'') | native_inspect、build |
| Drawing / Pages / Page | 项目包含页面及 LibTypes；Item 下标为 0 起，公开 page 参数从 1 起；新文档自带一页 | native_inspect、build |
| LibType / Symbols / Symbol | 文件中的符号定义与页面上的实例不同；Symbols.Add(LibType)，SetPosition 和 SymbolTexts；型号与料号保持证据原值 | native_library、build |
| Connections | 引脚 GetPosition 输出原厂整数坐标、PinName；普通引脚及跨接点需区别解释 | 原生读取 |
| Lines / Points | IsElectrical、AddPointXYZ；COM 坐标以 1/1000 mm 换算。本轮样例端点经原厂引脚读回和端子清单确认 | build、native_inspect |
| Lists / IPCsListConnData | CreateComponentList、CreateTerminalList、CreateCableList；GetDataSymbol 返回真实元件和连接索引 | native_lists |

典型流程：先核实项目身份、页面及符号库，再把库定义放置成实例，设设备位号，通过实际引脚坐标接线，保存并关闭；重新打开后核对页数、实例数、位号、坐标、引脚和原厂清单。线条看起来相接不构成电气验收依据。

端子列表的类型码以原厂 `TerminalListToExcel.pas` 为依据：4/5 为自身外/内连接，0/9 为外/内对端，1/8 为线号，2/7 为电缆，3/6 为信号，10 为跨接线。组件列表的数据类型为 0。电缆清单无记录时返回真实空清单，不能凭空增加电缆。

设备位号、功能/位置参考标识、交叉引用、PLC I/O、端子、电缆和柜内布局是不同工程对象。PLC 地址和真实产品选型需要项目或数据库证据。只读元件库文件索引不等同数据库选型成功；柜内机械符号不自动等同原理图电气符号。

本机还包含 ProjectGenerator.dll、PROMAN_UK.pdf、ELMAN_UK.pdf、DBMAN_UK.pdf、ConnMan_uk.pdf、ComponentWizard_UK.pdf、STANDARD 模板、SYMBOL、DATABASE 和原厂脚本。项目定义文件控制模板/子图、替换文本、分页及列表；它依赖存在的原厂模板和许可，不能把离线定义文件生成为“已生成原生项目”。本轮不自动安装这些厂商资源。

原厂 `ELMAN_UK.pdf` 第 1375-1377 页明确说明 FILESAVEAS .PDF / .DWG / .DXF 命令文件；Print 方法弹出打印对话框，不能作为无人值守 PDF API。批量导出仍需单独实测并检查生成文件。
