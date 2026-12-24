# 0.12.1 安全与厂商接口状态

这是开发方的初步静态复核，不是独立安全评估、法律意见、厂商批准或终端安全产品认证。正式准入仍BLOCKED。

| 项目 | 发现/证据 | 状态 |
|---|---|---|
| worker资产完整性 | 四资产固定SHA-256，JSON LF；未签名二进制仍为原0.12.0字节 | 哈希修复独立验证，不能推出安全性 |
| 签名 | 本机Get-AuthenticodeSignature检查worker EXE返回NotSigned；未尝试补签或伪造签名 | 确认未签名；发行签名/信任评估BLOCKED |
| IAT改写 | native/autoshop-headless/NativeInterop.cs:65声明VirtualProtect；122-159在本进程改写GetModuleFileNameW的IAT；此代码未修改和执行 | 独立安全评估BLOCKED |
| 固定ABI/运行库偏移 | 同文件87及后续固定VC90/MFC数据结构；AutoshopEngine等加载未公开厂商接口 | 厂商支持/条款边界BLOCKED |
| Defender/SAC/企业终端 | 未扫描认证、未做企业策略兼容性测试，不能把风险称为已发生误报或通过 | NOT RUN |
| 安全边界 | 七个MCP原生入口先验资产再拒绝；worker_call也拒绝；没有审批环境开关。CSV/绑定等离线功能保留 | 当前明确降级；不是完成准入 |
| 厂商支持接口 | 复用API_AUDIT的本机H530 Help713主题审计；本机4.12版本说明/工程转换材料属于人工编辑和交换工作流。公开官方搜索未给出本轮可验证的后台编程SDK/CLI契约 | 未建立受支持替代；BLOCKED |
| 依赖镜像 | 按原31个哈希、Windows CPython3.12 x64目标下载，TLS校验未禁用；结果见镜像证据 | 仅验证这套wheel组合，其他架构NOT RUN |

官方检索入口：[AutoShop资料搜索](https://www.inovance.com/portal/allResult?key=AutoShop)。[H5U与Easy 4.12编程手册](https://portal-file.inovance.com/owfile/ProdDoc/SC/19012249-SC/A20/19012249-SC_A20_H5U%20and%20Easy%20Series%20Programmable%20Logic%20Controller%20Programming%20Guide_EN_20260616.pdf)是工程语言/软件操作资料，不能仅据此推断可无人值守调用的工程编辑API。本轮没有联系厂商或借用第三方技能来替换厂商支持证明；没有分析或绕过受保护工程格式。

候选保留完整MIT源码和未签名worker供字节复现审阅。即使执行门禁阻止启动，静态文件仍可能受终端策略管理；因此此完整候选不作为企业分发安装包。若未来准备独立只读发行，应由构建侧明确剔除研究二进制并独立验收，不能称目前已经完成。

需要独立评估方/厂商明确：可分发的接口和ABI契约、是否提供不修改IAT的后台编程/编译SDK或签名服务、许可边界、版本支持、代码签名与企业安全适配验收条件。代码签名本身也不等于获得厂商许可或安全通过。本轮不请求或代替用户确认UAC，不改Defender/SAC/执行策略，不白名单、注入外部进程、关闭校验或规避许可。
