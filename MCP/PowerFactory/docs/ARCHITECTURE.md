# 架构与运行模式

## 共用调用链

```text
MCP stdio / CLI batch
        |
   Controller + contracts
        |
   专属 Python 子进程
        |
   PF2024Adapter
        |
   原厂 powerfactory.pyd
        |
   本地 PowerFactory SQLite 工作区
```

宿主 Python 和原厂解释器可以独立选择。控制器不导入原厂模块，先验证解释器位数和 `Python/<major.minor>/powerfactory.pyd` 是否匹配。原厂模块仅在 worker 中加载。版本选择依据 `powerfactory.__version__`，当前仅实现 `24.0` 适配层，实际测试版本为 `24.0.2`。

MCP 与 CLI 共享工具名、JSON 参数约束、授权检查和结构化结果。CLI 批处理遇到失败后停止后续调用，已完成的写入仍需回读。开发验收脚本分别测试多个工作流，并保留失败记录。

## Engine 模式

`GetApplicationExt` 在当前 worker 进程中创建原厂应用对象。不会连接或接管已有 GUI 实例。原厂手册明确说明，应用对象销毁后不能在同一 Python 进程再次启动，因此重连始终使用新 worker。

默认参数含 `/readonlymode` 和独立 `/instance` 标识。每个 worker 使用临时 INI，设置原厂 `advanced.engine=true` 和许可错误不弹窗，只继承原厂配置中的许可容器、服务器定位，不修改原安装 INI。结束时清理该会话文件。数据库驱动固定为 `sqlite`，不提供 OPC、C37、SCADA、远程数据库或设备控制工具。工作区写模式从已初始化的本地空目录开始，启动后通过原厂 `GetWorkspaceDirectory` 再次核对路径。

## 原生脚本模式

将 `examples/in_app_inspect.py` 关联到 PowerFactory 原厂 ComPython 对象。脚本通过 `GetApplication` 读取所在应用，读取同目录的 `in_app_job.json`，将结果写入包内 `runs/in-app-result.json`。

该入口只开放查询，不开放工程激活、计算、建模或任意 Python/DPL 执行。`run_job` 要求调用方显式传入原厂应用对象，不调用应用启动方法。配套示例应通过原厂 ComPython 执行。它不提供从外部附着 GUI 的功能。是否通过实际 ComPython 验证见验收报告，Engine 连接成功不能单独证明 GUI 绑定能力。

## 会话、超时与恢复

原厂调用按顺序在一个 worker 主线程执行。控制器使用锁避免多个 MCP 请求交错。原厂输出被重定向到诊断管道，JSON 协议使用单独的 stdout 文件描述符。

每个请求只有一次执行。超时或断开时终止本连接器拥有的 worker，返回 `outcome_unknown=true`，不终止其他 PowerFactory 或 Codex 任务。恢复时显式调用 `pf_connect`，重新选择工程并回读已写属性。不要推断失败响应代表数据库未发生变化。

## 结果有效性

原厂 `ComLdf.Execute` 返回 0 且 `IsLdfValid` 为真时创建 `run_id`，记录会话、工程、研究案例、方法和 UTC 时间。工程切换或模型编辑使该记录失效。读取前再次核对原厂有效标志与活动工程、案例。重新连接后必须重新计算。

`m:u`、`m:P:bus1` 等结果带有原厂单位。`GetAttributeUnit` 和 `GetAttributeDescription` 同时返回，以保留量纲与端口含义。

## 写入与持久化

`allow_write`、工作区标记、工程标记和逐次 `confirm=true` 共同界定授权范围。模型创建类使用白名单，不暴露原厂任意方法执行入口。

单个属性批次在写入前检查属性是否存在，写入失败时尝试恢复旧值，并报告恢复失败。原厂数据库可能随操作持久化。`WriteChangesToDb` 是刷新边界，不是所有操作的事务回滚保证。验收通过关闭、重开和读取数值独立验证保存结果。

