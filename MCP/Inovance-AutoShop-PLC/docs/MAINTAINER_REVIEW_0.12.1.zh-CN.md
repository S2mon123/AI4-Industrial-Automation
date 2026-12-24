> 记录阶段：以下为上传前的本地验收，保留其当时的NOT RUN状态。用户随后授权上传修复候选并复验；准确远端SHA和新拉取结果以源仓PR及Connector docs-only提案为准。原生执行与安全/厂商准入仍BLOCKED。

# 维护者反馈处理：0.12.1 本地候选

反馈来源：[Cai-aa PR#4评论](https://github.com/Cai-aa/EngiAxis-Connector/pull/4#issuecomment-8028687194)。原版本c34d896的两个JSON锁用了工作区CRLF哈希，Git原始blob与GitHub tarball是LF，维护者指出的问题已在本机复现。

修复不是允许两种字节或运行时归一化：发布JSON与锁明确LF，生成锁只在显式构建更新时做，运行时四文件逐字节严格比较，并要求完整固定键集合。打包器新增同一检查，损坏JSON不能出包。根与模块.gitattributes固定JSON换行；EXE/DLL原始字节不变。

| 资产 | 错误CRLF锁前缀 | 修正的LF锁前缀 |
|---|---|---|
| Worker.deps.json | 67d81ce5 | 06ab5935 |
| Worker.runtimeconfig.json | ca1a6b5b | ca866623 |

本轮同时将未经独立评估的社区原生后台保持阻塞，七个相关入口拒绝执行并不改工作区；工具列表仍31项，不能把数量当作原生可用功能。历史0.12.0原厂编译证据保留，0.12.1本轮没有执行worker或厂商编译。见[安全状态](SECURITY_REVIEW_0.12.1.zh-CN.md)。

已完成：58项离线测试、标准STDIO初始化/列工具/EOF、资产检查和后台门禁、离线CSV检查。清华/阿里镜像各下载31个原哈希wheel，分别新建环境离线哈希安装、pip check和实际MCP探活通过。PyPI主站本轮100秒下载未完成，记BLOCKED_TIMEOUT，不称哈希错误或已全源兼容。

Git原始blob、core.autocrlf=true干净检出、Git归档、实际GitHub旧tarball与本地补丁覆载、篡改负例及打包拒绝的最终测试记录在本地验收报告补齐。新的候选提交尚未推送，因此不能声称已从GitHub下载了修复提交；已直接下载的旧raw两个JSON本来就是正确LF字节，可与新锁逐字节核对。

开发维护命令：仓库根`python tools/inovance_assets.py --update`显式规范化/生成锁，`python tools/inovance_assets.py`只检查。模块目录`python -m unittest discover -s tests -q`、`python tests/probe.py`、`python tests/distribution_probe.py --out <新记录.json>`；后者测试实际STDIO、CSV、七个后台入口门禁和工作区不变，不执行native worker。

Connector候选按v1.11.2基线只增加docs说明与锁，当前远端另有v1.11.3，验证文档补丁能应用于该版本。没有手改20份生成产物；原远端PR#4和其他PLC/HMI/西门子工作未推送或改写。安全和厂商准入未完成前仍Open/Draft、禁止称为可正式上架。


## 最终本地复测

| 项目 | 结果 |
|---|---|
| 原GitHub raw两JSON与新LF锁 | PASS，逐字节相同；原CRLF锁复算一致 |
| 原GitHub c34d896 tarball实际STDIO | PASS_REPRODUCED_BUG，健康检查出现NATIVE_WORKER_ASSET_MISMATCH，未运行worker |
| 本地候选Git原始blob与完整锁 | PASS |
| core.autocrlf=true全新Git克隆 | PASS，实际STDIO、CSV、七个后台入口拒绝、工作区不变 |
| 本地Git tar.gz归档解包 | PASS，同上 |
| 实际下载的旧GitHub tarball加本地候选补丁 | PASS，同上；不称作已发布修复tarball |
| 四个资产逐一改字节、JSON改CRLF | PASS，全部实际MCP入口拒绝、工作区不变 |
| 真实tools/bundle.py正例/篡改负例 | PASS；负例退出1，没有生成ZIP |
| 清华、阿里31锁定wheel下载/新环境安装/pip check/MCP | PASS；两源wheel字节集合一致，保持原哈希 |
| PyPI主站同目标下载 | BLOCKED_TIMEOUT，100秒；其他平台/第二台机器NOT RUN |
| 新修复提交的GitHub raw/tarball重新拉取 | NOT RUN，按要求尚未推送；不能用本地补丁覆载冒充 |
| worker执行、Defender/SAC/企业终端验收、独立安全/厂商准入 | NOT RUN/BLOCKED；当前代码执行门禁生效，不称已修好全部准入问题 |

58项离线测试与31工具探活通过。完整脱敏证据见[evidence/maintainer-review-0.12.1.json](evidence/maintainer-review-0.12.1.json)。原生研究源码和历史记录保留，四资产中EXE/DLL完全未改；本轮没有执行该worker来规避终端拦截评估。
