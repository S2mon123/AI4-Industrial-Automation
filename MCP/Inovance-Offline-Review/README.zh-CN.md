# 汇川离线点表审阅 0.1.0

独立ID inovance-offline-review，公开7个实际可用的CSV、快照、绑定审阅工具；不列出门禁拒绝的工程工具。分发目录只有Python/文本/SVG，无研究EXE/DLL、C#挂钩、固定偏移实现、工程后台或预览功能。无需AutoShop、InoTouchPad或实物。

Windows CPython3.12 x64独立环境按`python -m pip install --require-hashes -r requirements.txt`安装30个固定哈希包，再运行`python -u start_mcp.py`。不捆绑wheel/解释器；标准MCP依赖可有平台扩展，不能将源码目录纯文本说成整个Python环境无二进制。

将CSV/TSV和绑定JSON放在专用目录，设置INOVANCE_OFFLINE_WORKSPACE，兼容AUTOSHOP_MCP_WORKSPACE。目录由用户/宿主初始化；默认演示用examples。先调用health。报告只写工作区reports的新UUID目录，不覆盖输入；无权限时修正目录，不能提权或关闭保护。

| 工具 | 用途 |
|---|---|
| inovance_offline_health | 版本/工作区就绪检查，无需工程软件 |
| inovance_normalize_export | 单表或同批双表归一化、分页、行号和SHA |
| inovance_compare_snapshots | 字段变化和待确认改名，不证明程序等价 |
| inovance_check_bindings | 类型、方向、命名空间、映射、范围/比例审核 |
| inovance_batch_review | 最多10份独立任务汇总 |
| inovance_generate_report | 重算审阅并创建JSON/Markdown和摘要 |
| inovance_validate_contract | 合同结构、数量和重复ID检查 |

支持H5uTcpMonitor旧GB2312及新版UTF16 BOM表、显式映射普通表。缺失信息保留UNKNOWN，不把UB地址猜成Modbus。direction=write只是声明，不操作设备。拒绝公式注入、坏行、路径越界/保留名、链接和资源超限。

examples/workflows.json对应catalog两条prompts，必须经实际入口验收。绑定审阅不等于InoTouchPad原生画面/控件制作。没有工程新建、编程、编译、下载、在线、仿真或GUI入口。研究0.12.x在原分支保留；新分发分支不含那些文件。维护者仍需完成构建侧安装argv、图标规范、工作区初始化、面板/技能模板及宿主全套验收。
