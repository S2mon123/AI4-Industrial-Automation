# CAXA 电子图板 MCP 0.5.1

提供 29 个工具。支持离线制图和独立 CAXA 会话。请先阅读 docs/API_AUDIT.zh-CN.md。

## 装配图 PDF

大幅矢量 PDF 请使用 caxa_assembly_plan 与 caxa_assembly_export，支持按颜色分层、旋转校正、矢量填充和人工校对文字。详见 [装配图操作说明](docs/ASSEMBLY.zh-CN.md)。

## 安装和连接

- 源码版需要 Windows x64、Python 3.12 和 tkinter。解压后运行 setup.cmd，按 requirements.txt 安装并自检。以后 Launch.cmd 打开桌面窗口，也可由 EngiAxis 配置 server.py。安装器使用独立 .venv。
- 免安装 MCP 包自带 Python 和模块依赖。解压到可写的本地目录，双击 Configure.cmd。这个包专用于 Agent，不含 tkinter 窗口。移动目录后重新运行配置程序。
- 自检生成 mcp-read.json、mcp-write.json 及对应的 codex-read.toml、codex-write.toml。按客户端导入其中一种或合并到已有配置，避免覆盖其他服务。默认只读。需要创建文件时选 write，操作仍需用户在 Windows 确认。客户端工具超时建议至少 300 秒。
- CAXA_MCP_WORKSPACE 为专用本地目录，图纸输入放在目录顶层。CAXA_MCP_MODE 默认为 read，写入为 sandbox_write。多安装版本用 CAXA_INSTALL_ROOT 指向含 Bin64 的安装目录。仅支持中文 2024 Build 24.0.0.17670 进行宿主作业。无宿主仍可做离线图纸规划与校验。
- 卸载时移除客户端对应配置并保存 workspace 下的工程成果。配置程序不修改系统注册表或用户全局设置。

## 建议先试的三项任务

1. 调用 caxa_example，name 选 panel。先预览，再用独立 CAXA 进程创建图纸副本。列出返回的图块位号和型号。
2. 将可信 EXB 放入工作区，要求读取指定文件中的圆、图层和图块属性。选择一个回读句柄，将半径改为 9 mm，生成新 EXB 并再次核验。
3. 取 electrical 示例，将 X1 及其标签沿水平方向移动 5 mm，检查线端、跨页网络和标签，导出 PDF 与端子表。

## 宿主任务

先用 caxa_health 确认安装和写入状态。caxa_host_fingerprint 读取指定 EXB 或 DXF 的 SHA-256。caxa_host_plan 接受以下三种输入中的一种。

- spec 和 page 用于新图，一次生成一页。
- filename 是工作区内的文件名。DXF 转 EXB，EXB 在独立目录中导出可检查的 DXF。
- parent 是已完成作业 ID。先用 caxa_host_inventory 获得模型句柄，再传 changes 数组，例如 [{"handle":"134","action":"attribute","tag":"TAG","value":"K11"}]。句柄只对当前作业有效。支持 move、copy、rotate、layer、radius、text、attribute、delete。旋转需 origin 与 number（度），移动和复制需 delta。改文字会替换原内容及行内格式。

执行 caxa_host_execute 时传入相同参数及计划返回的 job_id、digest。用户确认后，服务创建唯一目录，操作副本并保存回读结果。caxa_host_result 可按 ID 查状态。使用 caxa_host_snapshot 按作业 ID 浏览回读图或指定 lower 与 upper 毫米坐标查看局部。图层、块和属性通过 caxa_host_inventory 查询。中断或超时先核对目录和状态，不要自动重试。状态 VERIFIED 只验证支持的几何字段。REVIEW_REQUIRED 表示包含未完整校验的类型、差异或字体替换，READBACK 表示完成读取。RESULT_UNKNOWN 需要检查作业目录及独立进程。

## 绘图规范

文字支持 alignment、rotation（逆时针角度）、width_factor、height 和 font。示例 {"id":"tag","type":"text","text":"K1","points":[[100,80]],"alignment":"MIDDLE_CENTER","rotation":30,"width_factor":0.8}。图层通过 layers 指定 color、weight（百分之一毫米）、pattern、visible、locked、printable。多段线和矩形可指定 stroke_mm。caxa_corner 在同页两条共端点直线间生成圆角或等距倒角，caxa_polar_array 生成环形阵列。caxa_insert_blocks 支持本地符号定义、缩放和旋转插入、标签与型号属性。参考 examples/panel.json。

设备平移同步端子及对应直线端点，独立文字需同时选中。接线检查只处理声明的拓扑，不能自动重布复杂线网。创建后重新核对引线与标注。


## 专业工具

- caxa_trace 比对声明网表和实际 WIRE 线段。端子锚点须位于矩形设备边界，跨页配对用 wiring.links。精确坐标相等才连接，三线及以上节点须有 JUNCTION 层圆。未分段交叉一律送复核。配置了 wiring 的图纸出现错误会阻止导出。未配置时仅检查声明。wires.csv 的编号按 ID 排序生成，新增或删除导线可能改变编号。
- caxa_schedule 由文字实例生成圆圈和分页明细表。每页 14 行。EA_BOM_ 和 EA_RING_ 前缀仅供本工具使用，重建会替换该前缀对象。变更物料后须重新运行，直接编辑图元不会同步表格。
- caxa_annotate 添加基准框、表面标记、螺纹说明和公差框等静态图形。直线取首点，圆取朝向标注位置的圆周点。符号和值由用户提供，不校核标准，编辑后要检查引线。
- caxa_rebuild 从可信 PDF 页内容流提取描边直线，或从清晰 PNG/JPEG 提取连续横竖笔画。scale 必填，输入每 PDF 毫米或每像素对应的模型毫米。原点是提取结果包围框左下角。仅限本地可信小文件，未做不可信文档隔离。忽略 PDF 裁剪、曲线、文字、表单和嵌图。图片未做 OCR、倾斜修正、圆弧拟合或轮廓闭合。重建仅作草稿。
- 离线检查另运行 python tests/extra.py。完整依赖版本见 requirements-win64.lock.txt。

## 工程操作顺序

1. caxa_health 检查工作区。caxa_example 可读 shaft、plate、assembly、electrical。caxa_plate 可按毫米输入宽、高、孔径、边距、列数和行数。孔心边距统一，均布，输出节距、名义切割总长与净面积。无刀补、无引线。
2. caxa_query 按页、图层、类型和文字筛选。caxa_edit 只生成新规范。例子为 [{"action":"move","ids":["H0_0"],"delta":[2,0]}]。阵列 count 为新增份数，name 是 ID 前缀。旋转为逆时针角度，镜像以 origin 为基准。旋转同步文字角度，镜像文字须明确替换。替换实体须同 ID。操作后检查 caxa_compare 的字段变化。
3. caxa_contour 明确指定外框、孔 ID、厚度和密度。圆的面积精确计算，距离与相交采用 512 边形近似。近切状态请人工复核。caxa_tolerance_stack 按极值法做一维链，lower 和 upper 为相对公称值的有符号偏差，减环 sign=-1。示例见 tests/check.py。
4. caxa_plan 验证毫米、页号、边框、实体、BOM、端子和几何问题。caxa_preview 按页预览。caxa_export 使用同一 spec 和最新 digest，落盘到随机新目录。每页独立 DXF，审核 PDF 合并。audit.json 保存回读句柄、类型、层和产物哈希，checks.json 保存风险。PDF 仅供审阅，模型按 1:1 绘制，不含原生纸空间打印配置。
5. 旧图先将可信文本 DXF 副本置于工作区顶层。caxa_inspect_dxf 可查块属性及句柄。caxa_extract_dxf 用 sha256、handles、delta 提取 XY 毫米线、圆、圆弧、等宽为零且无凸度的轻量多段线和基础文字。空选集表示全部模型实体。抽取会重建图框和样式，无法保留源图全部语义。caxa_compare_dxf 限同源句柄，最多每组返回 500 项，元数据也可能引起变化。

## 使用边界

- 仅处理可信本地文件。限文本 DXF 8 MB，UTF-8 或 GB18030。无解析器进程隔离，不用于外部上传服务。工作区应只允许本人写入，禁用共享、映射盘及链接。读取图纸内容会将所选数据返回 MCP 宿主，保密图纸需检查宿主策略。
- 规范最多 12 页，每页 2000 实体，总计 20000 点。A0 至 A4，左下原点，绘图区 x 从 12 到宽减 12，y 从 30 到高减 12。圆弧按整圆预检。文字框为估计值，标注越界和碰撞仍需逐页复查。预览需本地中文字体。不会自动维护几何约束、标注关联、孔表或标题数据。编辑孔位后应同步更新说明并复算。
- 原始装配输入按每个实例一个文本代号统计，非 CAXA 原生气泡。电气示例包含显式端子锚点与跨页配对。无 DWG、OCR、GD&T 或国标合规认证。禁止将样例直接当生产依据。
- 支持的页面附带 .eap 实验数据，不能直接改扩展名作为 EXB。见 docs/API_AUDIT.zh-CN.md。
