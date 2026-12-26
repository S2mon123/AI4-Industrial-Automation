---
name: powerfactory-connector
description: Use the PowerFactory connector MCP or CLI to inspect local PowerFactory projects, model authorized offline copies, run native load flow, and extract results with verified units and provenance.
---

# PowerFactory Connector

## 选择入口

使用 `pf_health` 识别安装和解释器，再 `pf_connect` 读取实际版本、许可模块、工程和研究案例。健康检查不会验证许可证，成功导入模块也不等于计算成功。

外部入口创建独立 Engine 会话。当前 GUI 工程可先由用户通过原厂方式导出 PFD，再在已授权的隔离工作区中导入。原厂 ComPython 嵌入查询入口已提供，但从外部 Python 嵌套执行受到原厂限制，GUI 启动未实测。不要声称外部 Engine 已绑定 GUI。

## 查询与建模

使用 `pf_list_projects`、`pf_activate_project`、`pf_list_study_cases` 和 `pf_activate_study_case` 明确计算上下文。用返回的完整路径消除重名歧义。

先通过 `pf_list_objects`、`pf_list_types`、`pf_get_attributes` 和 `pf_topology` 确认类型、单位、引用和端口。设备端口通常指向节点下的 StaCubic。不要直接把节点对象赋给要求 cubicle 的属性。

只有用户已明确授权离线副本或隔离工作区的写操作，才使用写工具和 `confirm=true`。配置写权限本身不能代替用户授权。已有授权无需重复询问。写操作受本地工作区及工程标记限制，不能通过修改标记扩大范围。

用户已有 PFD 工程时，使用 `pf_import_project` 将指定文件导入隔离工作区的新文件夹，核对原文件摘要和返回工程路径，再选择工程与案例。该工具保留原文件。不要用仅接受 DZ 的 `ImportDz` 代替 PFD 导入。

通用写入使用原厂当前单位。赋值前先查单位和参数含义，选择已有实际类型或明确标注的合成参数，不虚构厂家设备型号。详细模型关系和验证层级见 [对象模型](references/object-model.md)。

## 计算与结果解释

`pf_run_load_flow` 通过原厂 ComLdf 执行。只有返回成功的 `run_id` 才调用 `pf_read_results`。切换案例、修改模型、重连或收到 `STALE_RESULTS` 后重新计算。

收到 `COMMAND_NOT_FOUND` 时，不在只读模式自动创建计算命令。在已有离线写入授权的工程和案例中，用 `pf_prepare_load_flow` 显式创建或配置平衡交流 ComLdf，再执行计算。

解释结果时给出工程、案例、原厂版本、run_id、变量、端口和单位。不能用负荷输入值代替计算结果。保持原厂功率符号含义，先核对方向再计算损耗或储能影响。

报告核对使用 `pf_native_report`，核对原厂 ElmRes/ComRes CSV 与直接属性读取。两条提取路径来自同一次求解，不代表独立求解器验证。`pf_export_results` 输出连接器的 HTML 和 SVG，不能称为原厂单线图或原厂 PDF。

原厂单线图另用 `pf_export_diagram`。先从 `pf_list_diagrams` 获取 IntGrfnet 路径，提供离线授权及需要的 run_id，再检查原厂返回码、SVG 元素数量和文件摘要。该工具通过原厂图形对象 Show 和 ComWr 导出，不调用鼠标键盘或截图。缺少原厂图形环境时应保留 BLOCKED，不能将连接器生成的电压图当作替代验收。

CLI 连续操作使用 `python cli.py session` 的 JSON-lines 请求。需要动态 run_id 的任务在同一会话读取成功响应后再发送后续请求，关闭 stdin 会结束会话。

`pf_bess_case` 仅提供静态充放电注入。SOC、动态控制器、真实电池和 RMS 稳定性需要单独验证。

## 异常处理与证据

超时或进程断开后，先显式重连并回读。不能自动重放写操作，也不能把失败响应解释为没有写入。许可错误保留原厂编号并使用原厂授权流程，不修改许可证。

把原厂实测、接口发现、模拟单元测试和计划功能分别说明。验收逐项采用 PASS、FAIL、BLOCKED、NOT RUN。当前版本基线和恢复行为见 [工作流说明](references/workflows.md)。

