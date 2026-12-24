> 0.12.1当前状态：原生后台执行BLOCKED，等待独立安全与厂商准入评估。以下0.12.0及更早原厂记录为历史证据，不是本候选可执行能力。见MAINTAINER_REVIEW_0.12.1.zh-CN.md。

# 0.12.0 兼容矩阵

唯一原厂实测工具链是 AutoShop 4.12.0.0，详见两个 native/profiles/*.json 的原始版本与 SHA-256。不能只看显示版本相同而跳过文件指纹。Windows x64、Python 3.12 x64，原生子进程 .NET 8 x86。未安装 AutoShop 时，协议/CSV 检查仍可运行；原生功能拒绝。

| 功能 | H5U | H3U | H3U-XA | H2U-XP | H1U-XP |
|---|---|---|---|---|---|
| 新建内部 LD，OR / NC / OUT，首次整理、两轮干净编译、重开回读 | PASS | PASS | PASS | PASS | PASS |
| 自定义两网络，AND / OR / NC / OUT | 本轮实测见证据 | 本轮实测见证据 | NOT RUN | NOT RUN | NOT RUN |
| 新写 ST 子程序、MAIN CALL、错误诊断和恢复 | 本轮回归见证据 | NOT RUN | NOT RUN | NOT RUN | NOT RUN |
| 任意既有原生网络逐元件编辑 | BLOCKED：既有工具仅限明确底稿和有限网络 | NOT RUN | NOT RUN | NOT RUN | NOT RUN |
| 通用外部 HCP/LD/ST 全依赖迁移 | BLOCKED | NOT RUN | NOT RUN | NOT RUN | NOT RUN |
| 定时器/计数器全库、硬件/运动/通讯 | NOT RUN（保留早期有限工具） | NOT RUN | NOT RUN | NOT RUN | NOT RUN |
| PLC 运行、在线、下载 | 不提供 | 不提供 | 不提供 | 不提供 | 不提供 |

`autoshop_list_cpu_models` 返回本机目录 53 个名称及原厂声明信息，全部标 CATALOG_ONLY_NOT_NATIVE_SUPPORT。H5U-A8、Easy 等没有本轮支持承诺。H5U-A8 _STB64 仍有编译阻塞。H1U/H2U 其他后缀不能按 XP 的结果推断。其他 AutoShop Build、其他操作系统、目标宿主五端、第二台干净机器均 NOT RUN。

InoTouchPad 不在本轮原生写入范围。现有 CSV/图像帮助器仅离线交换或预览。此模块没有 native HMI 自动制图能力。
