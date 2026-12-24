# 汇川 AutoShop PLC 0.12.0（离线试用）

一个软件入口对应一个 STDIO 服务，共 31 个工具。运行环境是 Windows x64、Python 3.12 x64。现有 H5U 工具保留；这一版新增 H123U 内部梯形图的受限编译验证，不扩展到实机功能。没有网络扫描、PLC 连接、下载或发布工具。

安装完整子目录，在独立虚拟环境执行 `python -m pip install --require-hashes -r requirements.txt`；使用该环境的解释器启动 `python -u start_mcp.py`。无需客户安装编译 SDK。原生功能另外需要合法安装的 AutoShop **4.12.0.0** 和 .NET 8 **x86** 运行时。依赖锁仅覆盖 Windows CPython 3.12 x64。没有安装 AutoShop 时仍可列工具、运行 CSV 检查；不是软件缺失时伪报已连接。

将 `AUTOSHOP_MCP_WORKSPACE` 设为新的绝对目录，所有成果和完整本地日志写入该工作区。将 `AUTOSHOP_ROOT` 设为安装根目录。健康检查不启动软件，不提权。宿主配置使用绝对路径 argv 数组，每项只启动一个服务；不修改正式 Codex 配置。输出只有协议 JSON，日志到 stderr，关闭输入正常退出。

## 新的梯形图入口

先调用 `autoshop_health`，再调用 `autoshop_cpu_ladder_demo`，参数如 `{"model":"H3U"}`。自定义逻辑用 `autoshop_build_cpu_ladder`：

```json
{"model":"H3U","networks":[{"any_of":["M20","M21"],"all_of":["M22"],"none_of":["M23"],"coil":"M30"},{"any_of":["M30"],"all_of":[],"none_of":["M24"],"coil":"M31"}]}
```

每次后台新建独立原生工程，再写 LD、原厂编译、关闭 worker 后重新打开回读。仅接受 1–16 个网络，线圈不重名，操作数限 M0–M999。any_of 是并联常开，随后 all_of 串联常开、none_of 串联常闭，最后一个 OUT。不是任意原生网络的通用编辑器。H123U 使用 ANI，H5U 使用 ANDI；文档所列其他机型不根据名字自动启用。

首次原厂编译可能整理新建 LD，单独记录整理前后哈希并核对 IL。随后冻结源块，删除旧编译产物，两轮原厂编译都必须零错误、无被拦截对话框、每块有非空中间产物、Output.prg 非空且哈希一致，最后新进程回读与请求 IL 相符，才返回 CPU_DEMO_NATIVE_VERIFIED。此结果不是运行模拟或实机验证。

H5U 的 `autoshop_synthetic_native_workflow` 从新需求生成 ST 子程序并让 MAIN 调用，编译后重新打开核对正文。`fault=missing_symbol` 是受控错误诊断实验。H123U ST/FB、定时计数器、运动、通讯和实机未在新机型上验证，不据此承诺。

## 既有能力与边界

双 CSV 归一化、变量/绑定检查、差异和报告可独立使用。早期湿度迁移、有限串并联编辑、ST 与定时计数器工具依赖其明确指定的兼容隔离底稿和文件 CLI，不能把固定底稿复制叫作任意 HCP 导入。当前公共包不附带客户工程或底稿，缺少前置条件会拒绝。有限 ST VM 只证明该子集的离线逻辑；静态 HMI 图库、CSV 和预览不证明原生 InoTouchPad 写入。

[兼容矩阵](docs/COMPATIBILITY.zh-CN.md)、[实测与复现](docs/VERIFICATION.zh-CN.md)、[开源来源](docs/UPSTREAMS.md)、[许可清单](THIRD_PARTY_NOTICES.md)。历史接口调查文档仅保留背景，不扩大此版本的支持范围。社区 worker 通过未公开厂商内部接口工作，不是汇川官方 SDK。没有获得独立厂商入口的 A8 _STB64 编译问题仍未归因，也未解决。

卸载时先停止服务、删除宿主中自行添加的这一条配置，再删除隔离环境及模块目录。工作区需另行保留。回滚用已校验的旧版完整目录和独立环境，不能在当前环境混装旧依赖。当前仓库不修改宿主配置或自动删除工作区。第二台机器和市场五端安装未验证。
