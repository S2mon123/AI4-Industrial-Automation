# 原厂接口依据与许可边界

## 版本适用范围

已安装原厂 Python 模块为 `24.0.2`，可执行文件版本为 `24.0.2.0`。本机安装含 Python 3.8、3.9、3.10、3.11、3.12 的原厂模块，候选验收使用 CPython 3.12.7 x64。支持适配器与已测试组合分别记录，未将 2025、2026 或其他 ABI 组合作为通过项。独立 SP 标签未确认。

`runtime_info` 在真实连接响应中记录 SDK 模块路径和 SHA-256、运行解释器版本及位数、桥接加载文件和 `external-GetApplicationExt-owned-process` 模式。该记录用于核对实际加载对象，不包含许可激活码。

## 文档与实现映射

| 本机原厂资料 | 采用内容 | 代码或验证位置 |
| --- | --- | --- |
| `Help/PythonReference_en.pdf`，PF2024，2024-01-15，r108412 | GetApplicationExt、DataObject、Application、ComLdf、ElmRes、ComRes、IntPrj、IntCase | `native.py`、`adapters/pf2024.py`、`reports.py` |
| 同手册的 IntGrfnet.Show 与 ComWr.ExportGraphicTab | 原厂图形页激活与单线图 SVG 导出，PDF 页 493、380 | `pf_export_diagram`，MCP 公开入口日志 |
| `Help/AdvancedInstallationAndConfigurationManual_en.pdf`，PF2024 | 本地 SQLite、只读、workspace、instance、INI 及 Engine 模式 | 原厂 worker 启动与工作区回读 |
| `Help/UserManual_en.pdf`，PF2024 | 工程结构、类型引用、脚本、潮流及结果展示 | 对象知识库、PFD 教程工作流 |
| `Help/ErrorCodeReference_en.pdf`，PF2024 | 3000 系列许可、4002 数据库占用、7000 同进程重启限制 | 稳定错误分类与新 worker 恢复 |
| `Help/TechRef/TechRef_CommonResultVariables_LoadFlow.pdf` | 电压、角度、端口功率和负载率 | 逐属性返回原厂单位及描述 |
| ExternalGrid、GeneralLoad、StaticGenerator、CableSystem、2-W-Transformer 技术参考 | 元件类型、端口和计算关系 | 合成小网、教程中的线缆类型、变压器与同步机查询 |
| `TechRef_PV_System.pdf`、`TechRef_Battery.pdf`、`Templates/TechRef_WECC_BESS.pdf` | 光伏、直流 Battery、动态储能边界 | 文档发现，相关独立建模和动态验收未运行 |
| `Api/PowerFactory Api.pdf`、版本化 C++ 头文件、原厂 ApiExample 源码 | C++ API、DGS 导入/求解/导出示例结构 | 已调查，未单独编译 C++ 桥接 |
| DPL Reference、外部 DPL 函数及示例目录 | 脚本运行模式与原厂替代接口边界 | 已调查，不开放任意 DPL 执行 |
| `Python/3.12/powerfactory.pyi` | 候选签名和方法名 | 以原厂实测为最终依据，未将 stub 全部签名宣称可用 |
| `localisation/en-GB/tutorials/Base/LoadFlow.pfd` | 原厂八母线、十线路教程 | 隔离导入、原厂潮流、66 个导出数值核对及保存重开 |

完整原厂文档清点与 SHA-256 见 `source-manifest.json`。阅读方式为目录清点、文档索引和相关章节精读，没有声称穷尽所有 API 或元件。没有复制手册正文进入交付包。

## 发现候选与原厂验证

安装的 `datascheme.db` 含旧版本模式信息，仅用于发现 ComPfdimport、ComPython 候选字段。当前版本再通过 `HasAttribute` 和实际调用验证，运行时无需该文件。无参数 `GetAttributes` 的 stub 调用在本机不成立，因此通用查询采用具名属性、原厂描述和单位。

ComSvgexport 的 SetObject 面向注释层或组，不能据名称推断其等于整张单线图导出。候选使用原厂文档明确描述的 ComWr.ExportGraphicTab。第一次测试因 desktop inactive 返回 1，增加原厂 IntGrfnet.Show 后导出成功，未启用 Computer Use 或 Application.Show。

## 授权与分发

原厂 GetApplicationExt 连接成功，LicenceHasModule 的 script、stab、stabemt、qdynsim 标志由接口读取。模块标志和一次合法运行不等于对许可合同用途的认证。仅在用户本机已授权接口范围内运行，未改变许可配置、激活文件或容器。

归档包含原创代码、候选清单、测试和生成结果证据，以及保留许可证元数据的第三方依赖 wheel。原厂二进制、库数据库、示例 PFD、许可值、文档全文和临时 session.ini 均排除。原厂教程仍位于本机合法安装中，测试只保存来源摘要和结果，不分发原始工程。

