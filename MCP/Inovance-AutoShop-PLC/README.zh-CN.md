# 汇川 AutoShop PLC 0.12.1 本地审阅候选

本轮按维护者反馈修复发布字节一致性，同时将依赖未公开内部接口的原生后台保持阻塞，等待独立安全评估和厂商条款审查。当前不是市场成品，不把“资产哈希正确”当成原生编程或安全准入通过。

四个worker资产仍逐字节严格核验；两个JSON采用LF，锁值依据实际发布字节生成。空锁、缺文件、内容变化以及LF改CRLF均拒绝。运行时不修补文件、不归一化字节、不忽略哈希。开发者可在仓库根使用`python tools/inovance_assets.py --update`显式规范化并生成锁，之后检查及打包必须通过`python tools/inovance_assets.py`。

31项工具保留，CSV检查、绑定审阅等离线入口可用。七个依赖原生worker的工具在入口先核验资产，再返回`NATIVE_BACKEND_SECURITY_REVIEW_REQUIRED`；不启动worker、不写构建目录。健康检查分别返回worker_asset_integrity、native_compile=false及审核门禁。没有环境变量开关可以把独立评估视为已通过。

运行环境限Windows CPython3.12 x64，按requirements.txt哈希锁安装后运行`python -u start_mcp.py`。使用独立绝对AUTOSHOP_MCP_WORKSPACE；无AutoShop仍可列工具及检查CSV。仍含未签名worker的完整源码候选只供审阅，不是企业安装/分发许可，也没有通过Defender/SAC/企业终端产品验收。

[维护者反馈处理和分发测试](docs/MAINTAINER_REVIEW_0.12.1.zh-CN.md)、[安全与厂商接口评估](docs/SECURITY_REVIEW_0.12.1.zh-CN.md)列明PASS/FAIL/BLOCKED/NOT RUN。0.12.0原生LD/ST/编译证据保留为历史记录，不能称本候选原生可执行。InoTouchPad本轮没有新增工作，既有CSV/静态预览不作为原生界面证据。

本地复测阶段没有推送。随后用户授权将修复分支上传并进行GitHub原始字节/归档复验；准确远端SHA与结果记录在对应PR及Connector docs-only提案，不把上传视作准入。没有合并、发布、提权、系统安全配置变更、GUI自动化或设备连接/下载。其他PLC/HMI模块保持原提交字节。
