> 0.12.1当前状态：原生后台执行BLOCKED，等待独立安全与厂商准入评估。以下0.12.0及更早原厂记录为历史证据，不是本候选可执行能力。见MAINTAINER_REVIEW_0.12.1.zh-CN.md。

# 无窗口 H5U 原厂编译（开发中）

本页只说明 0.4.0 开发中的 `autoshop_compile_h5u_native`。它不是通用 AutoShop SDK，不提供下载、运行、在线修改或受保护工程处理。所有界面展示只能作为检查；写入和编译走后台工具。

## 前提

- 已在本机安装并获授权使用的 AutoShop；本机实测版本为 4.12.0.0。
- `AUTOSHOP_ROOT` 指向 AutoShop 安装目录，例如 `C:\Program Files (x86)\Inovance Control\AutoShop`。
- 目标机有 .NET 8 x86 运行时。插件内 `native/worker/` 已带 MIT 许可的框架依赖 worker；如需重新构建，使用 .NET 8 SDK 构建 `native/autoshop-headless/InovanceAutoshop.Worker.csproj`，源码和许可证见该目录。
- `autoshop_health` 的 `native_compile` 只有在 worker、profile 和 `AUTOSHOP_ROOT` 都配置且 12 个原厂文件的大小与 SHA-256 校验通过时才为 true；错误版本会返回 `NATIVE_TOOLCHAIN_MISMATCH`。

## 调用方式和结果

先用 `autoshop_build_h5u_files` 或 `autoshop_insert_ladder` 生成一个 `builds/<32位十六进制>` 构建，再把同一 folder 传给：

~~~json
{"folder":"builds/0123456789abcdef0123456789abcdef"}
~~~

工具行为：

1. 只接受匹配 `builds/<32位十六进制>` 的插件构建，核对 `result.json` 的状态、项目和全部 H5U 文件哈希；任何增删改都会返回 `ARTIFACT_CHANGED`。
2. 复制到新的隔离构建目录，不修改源构建。
3. 按 `native/profiles/autoshop-4.12.0.0.json` 对 12 个原厂文件做精确大小和 SHA-256 核验；不匹配返回 `NATIVE_TOOLCHAIN_MISMATCH`，不尝试初始化未验证版本。
4. 通过独立 x86 进程加载本机授权安装的原厂引擎执行 H5U 编译。不打开 AutoShop 窗口，不发送窗口消息，不使用键鼠、剪贴板或 UI Automation。
5. 成功必须同时满足：`compileCompleted=true`、`errorCount=0`、无 `stPretreatDiagnostics`、无被抑制弹窗、`Output.prg` 与 `userprog.prg` 均存在且非空。此时返回 `status=NATIVE_COMPILED`、`native_compile=true`，并在新目录写入 `native-compile.json`（包含原厂诊断、产物大小、哈希、工具链 profile 和 worker 指纹）。
6. 原厂编译失败返回 `status=NATIVE_COMPILE_FAILED`、`native_compile=false`，保留原厂诊断；不能把失败时的部分产物（例如失败样例中 252 字节的 Output.prg）当成完整编译结果。

## 本机验证范围

- AutoShop 4.12.0.0 中文、H5U、插件生成的 9 网络 / 469 变量湿度工程副本。
- 0 错误、0 警告，生成非空 Output.prg 与 userprog.prg。
- 删除变量引用（`V9999`）和 `REAL` 到 `INT` 的隐式赋值负例均返回真实错误诊断并失败；同一副本修正后通过。
- 独立 worker 进程重开工程后 POU 结构、9 个 MAIN 网络和 469 个变量仍可读；另用独立 AutoShop 实例打开编译复制件并由界面确认工程树和 MAIN 网络可见，未在界面编辑或编译。
- 尚未验证：其他 AutoShop 版本/补丁、其他 PLC 系列、其他工程结构、受保护工程、HMI、下载与现场运行。

## 翻译器配套修正

针对原厂编译拒绝的两类模式，translate.py 已做有界修正：

- SCL/LD 中的 `%X0` 位访问输出为 H5U LiteST 支持的 `Vxxxx.0`，不再改写为 `(Vxxxx AND 1) <> 0`。
- 对标量赋值（简单变量到变量）插入显式转换，例如 `REAL_TO_INT`、`INT_TO_REAL`。转换表见 `src/translate.py`。非简单表达式和未知类型仍可能需要人工复核；不能把离线 VM 测试通过当作完整类型/语义等价证明。

位访问语法参考本机 AutoShopH530User 帮助和随本机资料附带的 H5U/Easy 编程与应用手册（支持 BYTE、INT、DINT 变量的 `变量名.位号`）。

## 许可与供应链

worker 来自 jkdodin2003/inovance-autoshop-mcp（MIT），固定到提交 `3a2fea780faef81c3065e3dcce3e8c7397d7f9cb`，详见 `native/autoshop-headless/LICENSE`、`UPSTREAM_REVISION.txt` 和根目录 `THIRD_PARTY_NOTICES.md`。它调用 AutoShop 未公开内部接口，不是汇川官方支持的接口；AutoShop 或其 DLL 的许可不受本项目 MIT 许可覆盖。商业发布前须法务/许可复核，并为每个目标 AutoShop 版本重新生成 profile、核对文件指纹、运行正负例和重开测试。

插件及公开源码包不得包含原厂 DLL、安装器、手册、客户工程或本机绝对路径。当前 profile 只记录版本和公共二进制指纹，不包含厂商二进制。
