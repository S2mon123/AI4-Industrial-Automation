# 0.3.0 设计与验证契约

当前原厂基线固定为 V17.0.2.56，原厂坐标单位为 1/1000 mm。公开计划用 mm；rotation 是 0-3599 的整数角度十分位。非零库变体没有通过本机验证，显式请求将返回 BLOCKED。

## 最小意图结构

`schema` 为 `pcs-electrical-intent-1`；含 title、devices、pages、nets、connections。可保存待验证的 junctions、crossovers、references，但这些能力目前禁止执行并返回 BLOCKED。

- devices：每个元素有稳定 id、唯一 tag。多个独立设备不得复用位号。
- pages：稳定 id、唯一 number、title、symbols，以及可选普通图形 lines。page_function 当前仅 0/1 实测；ref_des_location/ref_des_function 为页面参考标识文本，不等于跨页电气连接。
- symbols：全工程唯一 id、device_id、与设备 tag 一致的 name、工作区 file、x_mm/y_mm、可选 rotation，以及 pins。pins 声明 id、真实原厂 index，可选 expected_name、required。以库和原厂读回为准，不用名字猜引脚索引。
- nets：全工程唯一 id。当前不接受未经实现的潜在供电、PLC 或安全字段，以免静默忽略规则。
- connections：唯一 id、存在的 net_id、from/to 端点（symbol_id+pin_id），可选 via_mm。端点由实际原厂引脚定位。不得以任意坐标冒充引脚。
- lines：只作非电气图形。具有电气意图的连接必须用 connections，不使用原始电气线替代。

本契约验证的是声明结构、引脚对和有限原厂关系，不模拟触点动作、不认证设备参数、PLC 行为或功能安全。模型缺少制造商端口容量时也不能声称检查了端口容量。

## 元件数据

type/article/pin_names 只有在 component_binding 验证通过后才能写入。component_details 返回数据库 SHA、记录 SHA、选定 symbol_index、完整关联符号库存及其摘要。stage_component 把真实符号与绑定写入新工作区；build 再核对所有证据，源变化则拒绝。

只放置一个线圈符号，不代表同一真实元件的主触点、辅助触点、原厂分组与交叉引用也已完成。多表示元件的选中部分保持 PARTIAL，完整多表示实施保持 BLOCKED。采购数量不从符号实例数推导。

## 读回和核验

native_capture 的原厂快照包括单次打开工程中的全部页面、符号、引脚、线、Joins、原厂组件/零件/端子/电缆列表、文档 PID/FullName、源工程 SHA 和会话身份。返回 capture_artifact 文件及摘要。

native_verify 需要 filename、sha256、intent_file、intent_sha256，执行新读取后比较；返回 capture 和 verification。verify_snapshot 需要 intent_file、intent_sha256、snapshot_file、snapshot_sha256，不连接原厂，且 native_read_this_call=false。

不能用旧捕获句柄重绑新会话。校验器通过页号、位号、位置绑定稳定 ID，再核实旋转、页面属性、真实引脚和原厂端子/电缆关系。坐标只用于身份绑定，不是连通证据。缺边或超出已覆盖关系的部分返回 PARTIAL，额外原厂边或对象差异返回 FAIL。

## 状态与重试

MCP 的 ok=true 仅表示取得结构化结果。写入时必须查看 result.state：PASS / PARTIAL / BLOCKED / FAIL / UNKNOWN / RUNNING。只有所有子范围满足目标且原厂核验通过时才可说 PASS。

同一 job_id 永久绑定操作、完整规范化输入、全部源摘要、exe/TLB 和运行源码摘要。不能通过改 operation、改源或更新源码重放旧任务号。读 job 查询对账，未知结果保留，不自动再次执行。新修复验证应新建任务并保留旧任务收据。

源文件先双检并生成只读快照。完成后复查原源摘要。编辑只有新输出副本可写，连接元件的移动/旋转受原厂关系与线段检测约束。没有明确原意图时，编辑仅能说明“已观察到的关系未变”，状态不提升为完整电气 PASS。
