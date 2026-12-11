# V16 专用 LAD 原生后端

使用 V16 的 `Siemens.Engineering.dll`，与 V21 分程序集后端独立。
Python MCP 只调用固定的 .NET Framework x64 主机；主机通过 Siemens API 创建独立项目、
CPU、符号表，导入 LAD 并编译、保存和重导。没有键鼠、窗口消息、Computer Use 或下载接口。

## 固定工具

- `siemens_v16_probe`：读取真实 API 身份与运行中的 Portal 列表。
- `siemens_v16_hmi`：V16 经典 HMI 的独立工程创建/打开、XML 导入导出、公开元数据与编译测试；当前 Runtime 验证未通过。
- `siemens_v16_doc_search` / `siemens_v16_doc_read` / `siemens_v16_api_read`：本地 V16 帮助/API 查询，不启动 TIA。
- `siemens_v16_session_status`：只读本宿主 PID 与阶段，不新建连接。
- `siemens_v16_review_motor_lad_demo`：打开已保存示例，编译整站硬件/软件、导出代码与变量并显示 OB1；不导入源码或请求保存工程。
- `siemens_v16_resume_motor_lad_demo`：按精确路径恢复已保存的独立示例，复用本会话连接。
- `siemens_v16_create_motor_lad_demo`：在配置的试验目录创建新工程，拒绝覆盖；
  使用新 CPU 的原生 OB1 导出为基底生成两个 LAD 网络，导入、编译及重导验证。

示例为 S7-1200 CPU 1214C DC/DC/DC，固件标识取配置；全部设备操作均为离线工程配置。
程序使用 Stop_OK、Overload_OK、正反启动与正反输出，具备自锁、互锁及静止时的双启动抑制。
其按钮逻辑采用电平条件，不能据此宣称具备上升沿启动或防止保持启动按钮后的再启动功能。

## 构建与依赖

私有配置需要 `native_host`、`api_dir`、`workspace_root`、`cpu_type`、`with_ui` 和
`allow_demo_authoring`；文档工具还需 `docs_index_directory`。用 [build.py](build.py) 编译真实 V16 引用，不复制厂商 DLL：

```text
python build.py --config <PRIVATE_V16_SETTINGS_JSON>
python server.py --config <PRIVATE_V16_SETTINGS_JSON>
```

需要 Windows .NET Framework 编译器、MCP Python SDK 与 lxml。API DLL 版本需为 16；
运行账户需按 Siemens 要求具备 Openness 权限。

## 验证

`python -m unittest discover -s .` 可运行离线梯形图与文档检查。本机原生测试应使用独立 V16 工程，完成导入、编译、保存及重导核对。文档索引、应用信任记录、厂商文件与原生测试工程存放在本机开发目录。

桌面检查可使用 `run_mcp.py --action review --hold-for-review`。在对应 Portal 关闭之前保持 MCP 会话，由操作者按西门子界面完成授权。
