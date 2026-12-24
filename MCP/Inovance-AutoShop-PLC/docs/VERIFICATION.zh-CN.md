> 0.12.1当前状态：原生后台执行BLOCKED，等待独立安全与厂商准入评估。以下0.12.0及更早原厂记录为历史证据，不是本候选可执行能力。见MAINTAINER_REVIEW_0.12.1.zh-CN.md。

# 0.12.0 验证与复现

测试日期 2026-12-24。所有原生操作通过包内 STDIO MCP 入口，在新生成合成工程中进行；没有 GUI/Computer Use、现场连接或下载。厂商工具链 AutoShop 4.12.0.0，原始指纹见 native/profiles；worker 摘要见 native/worker-lock.json。

| 检查 | 结果与证据 |
|---|---|
| 独立中文/空格路径解包、Python 3.12 x64 新虚拟环境、哈希锁离线安装 | 本机 PASS；不携带 wheelhouse 给外部用户 |
| initialize / tools/list / 31 工具 / CSV 绑定与差异 / 路径拒绝 / stdin EOF | tests/probe.py，本机 PASS |
| 离线合同、迁移子集、路径/哈希、防并发、进程超时清理与故障恢复 | unittest 52 项 PASS；不是原生支持证明 |
| 五个 CPU 最小内部 LD，从零创建、原厂编译、两轮冻结源和稳定输出、新进程重开 | PASS，evidence/native-smoke.json |
| H5U / H3U 自定义两个网络，串联/并联/常闭/OUT | PASS，同上；其余型号自定义多网络 NOT RUN |
| H3U 未定义操作数 | 原厂拒绝并返回“符号未定义”；不是成功构建 |
| H5U ST MissingProof 未定义符号 | 原厂错误数 1、NATIVE_COMPILE_FAILED；worker 通信退出 0 与编译失败分开记录 |
| 去掉受控故意错误的新 ST 正例 | 以 evidence/native-smoke.json 实际记录为准，要求 MAIN CALL、正文回读和非空原生输出 |
| 命令行错误状态 | run_native_example.py 根据 native_compile 返回 0/1；异常非零；不把 worker 的通信退出码当编译结果 |
| 第二台机器、完整目标宿主、五端分发、实机 | NOT RUN |

首次新建 .LD 经原厂编译会被整理；initialization 记录原始及整理后哈希，并核对 IL 内容。正式两轮均清除 Output.prg/userprog.prg/Compile，要求源块哈希不变、各 .LD 有非空 .compile、中间阶段无被拦截对话框、Output.prg 非空且两轮相同。最终 inspect 在新 worker 进程读取。结果目录仅给相对路径；完整厂商步骤日志和原生文件留在用户工作区，不随源码上传。

在有合法前置软件的本机，设置 AUTOSHOP_ROOT、选择新工作区后运行：

```powershell
python -m unittest discover -s tests -q
python tests/probe.py
python tests/native_smoke.py --out <新的证据目录>/native-smoke.json
python run_native_example.py --kind st --fault --out <新的证据目录>/st-negative.json
```

最后一个命令预期退出 1，并给出真实原厂编译诊断。正常使用去掉 --fault。native_smoke 自身在预期负例得到正确诊断后继续验证恢复；任何断言失败都会非零退出并保留已完成阶段。只重跑原生用例时使用新 --out，不能覆写旧证据。

首次 rc1 包内验收曾因错误地要求 worker_exit 非零而 FAIL：实际已有 NATIVE_COMPILE_FAILED 和错误数 1。修正验收条件并新增用户 CLI 的语义退出码，保留原失败原始记录；没有改原厂诊断、隐藏错误或复用旧编译产物。

既有湿度底稿/外部工程、A8、ST 容器完整依赖迁移没有作为本轮新机型证据。53 个本机目录名称均只识别，不把它们计入原生支持数量。公开证据是脱敏结果，包含工作区相对路径和工件 SHA；客户工程和厂商文件不分发。
