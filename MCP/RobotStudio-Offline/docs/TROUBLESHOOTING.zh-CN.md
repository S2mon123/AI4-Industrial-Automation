# 故障提示与恢复

| 提示/状态 | 处理 |
|---|---|
| INSTALLATION_NOT_FOUND / AMBIGUOUS_INSTALLATION / SDK_MISMATCH | 用 rs_environment 核对候选，显式指定合法本地 25.3.11371.0 安装；不要复制混合版本 DLL |
| ASCII_RUNTIME_REQUIRED / 权限不足 / reparse path | 为当前用户选择独立、可写、非映射/符号链接的 ASCII 缓存目录，工作站目录可中文 |
| ROBOTWARE_MEDIA_MISSING | 正常安装官方 RW6.16.0025 介质；必要时私有配置 robotware_media 指向本机合法介质目录，不上传介质 |
| BRIDGE_UNAVAILABLE / LOCAL_FILE_MISSING | 区分未安装、未启动、配置错误、受保护目录；用相同外置配置启动专用进程和 MCP |
| UNAUTHORIZED | 配置与加载进程 token 不一致；核对 031 标记指向的配置，保存后正常重启专用进程，不将 token 输出到聊天 |
| ACCESS_DENIED | 默认只读；确需离线写入时安装加 -AllowOfflineWrites 并重启。stop/status/query/disconnect 仍允许 |
| OUTPUT_EXISTS / SESSION_EXISTS / ACTIVE_PROJECT_EXISTS | 保留已有成果；使用新名称/新输出，保存并关闭自己的工作站，不接管用户活动工程 |
| OUTCOME_UNKNOWN / 超时 / IPC 坏响应 | 保存 request_id；用 rs_request_status 查询同一 ID。核对私有回执、实际 VC/RAPID 状态和输出。禁止自动新 ID 重试、自动恢复运行 |
| REQUEST_ID_CONFLICT | 同一个 ID 不能对应不同参数/操作；先对账原请求，再为明确的新操作选择新 ID |
| STOP_UNCONFIRMED | 当前不能确认停下；保持状态未知并阻断新运行/场景修改，查询并显式重试停止。不能把关闭客户端或 UI 卡死当作已停止 |
| CONTROLLER_PROGRAM_ALREADY_RUNNING | 不接管现有虚拟程序，先在专用原厂环境确认其归属和停止状态 |
| VALIDATION_REQUIRED / RAPID_SYNC_REQUIRED | 重新验证当前机器人/路径/几何/负载/工具工件，再同步；断开、几何及指令改动会使旧结果失效 |
| SESSION_LIMIT | 普通写请求配额耗尽；停止/状态/查询/断开仍可用，确认停止并保存后重新启动专用桥接会话 |
| UNSUPPORTED_TOPOLOGY / MIXED_FRAME_PATH_UNSUPPORTED / UNSUPPORTED_FRAME_MODE | 使用当前明确支持的六轴固定基座、单工具工件、静态工件链路，其他配置需独立开发验收 |

客户端持久回执位于私有 workspace/requests。重复的同 ID 同参数写请求返回原结果，
未确认请求保持未知且不重发。worker 在超时后仅终止自己启动的 worker，可能留下部分
原厂输出；先人工检查，不自动删除控制器目录重试。配置/回执/原厂资源不要随源码打包。

`rs_controller_disconnect` 对本插件拥有的运行先停止并确认，再释放 PC SDK 客户端；
不请求关闭控制器，也不证明无关程序已停。重连不自动恢复运动并要求重新验证/同步。
OS/RobotStudio UI 完全卡死时预留控制队列也不能保证响应，停止功能不属于安全等级控制。
