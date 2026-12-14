# CAXA 电子图板 MCP 0.4.0 工程试用版

面向 Windows x64 和 Python 3.12。可独立运行，无需启动 CAXA。当前交付 DXF 交换图与审阅 PDF。原生桥接仅提供实验源码，不能从 MCP 直接修改正在打开的 EXB。

## 快速试用

解压到可写目录，进入 MCP/CAXA-CAD-2D。首次运行 setup.cmd，要求已装 Python 3.12 x64 并带 tkinter。以后双击 Launch.cmd。窗口可以调整孔板、翻页、打开 JSON、提取可信图纸和导出当前预览。参数修改后先点生成，窗口始终导出最后生成的图纸。安装脚本只创建模块内虚拟环境。MCP 与桌面窗口可分别使用。

## 0.4 工程工具

- caxa_trace 比对声明网表和实际 WIRE 线段。端子锚点须位于矩形设备边界，跨页配对用 wiring.links。精确坐标相等才连接，三线及以上节点须有 JUNCTION 层圆。未分段交叉一律送复核。配置了 wiring 的图纸出现错误会阻止导出。未配置时仅检查声明。wires.csv 的编号按 ID 排序生成，新增或删除导线可能改变编号。
- caxa_schedule 由文字实例生成圆圈和分页明细表。每页 14 行。EA_BOM_ 和 EA_RING_ 前缀仅供本工具使用，重建会替换该前缀对象。变更物料后须重新运行，直接编辑图元不会同步表格。
- caxa_annotate 添加基准框、表面标记、螺纹说明和公差框等静态图形。直线取首点，圆取朝向标注位置的圆周点。符号和值由用户提供，不校核标准，编辑后要检查引线。
- caxa_rebuild 从可信 PDF 页内容流提取描边直线，或从清晰 PNG/JPEG 提取连续横竖笔画。scale 必填，输入每 PDF 毫米或每像素对应的模型毫米。原点是提取结果包围框左下角。仅限本地可信小文件，未做不可信文档隔离。忽略 PDF 裁剪、曲线、文字、表单和嵌图。图片未做 OCR、倾斜修正、圆弧拟合或轮廓闭合。重建仅作草稿。
- 离线检查另运行 python tests/extra.py。完整依赖版本见 requirements-win64.lock.txt。

## 安装

解压后在本模块目录执行 PowerShell 命令。保留目录结构，不需要管理员权限。安装需要可信 Python 包源。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-win64.lock.txt
.\.venv\Scripts\python.exe tests/check.py
.\.venv\Scripts\python.exe -u server.py
```

最后一行启动后等待 JSON-RPC。宿主注册时 command 填 .venv 下 python.exe 的绝对路径，args 填 ["-u","模块绝对路径/server.py"]，环境变量 CAXA_MCP_WORKSPACE 填预先创建的本机专用目录。默认只读。允许出图时设置 CAXA_MCP_MODE=sandbox_write。每次导出都要在本机交互桌面确认。取消或关闭弹窗不会出图。卸载时移除宿主注册，单独保留工程目录。仓根 catalog.json 供接入方适配，未修改已有连接器。

## 工程操作顺序

1. caxa_health 检查工作区。caxa_example 可读 shaft、plate、assembly、electrical。caxa_plate 可按毫米输入宽、高、孔径、边距、列数和行数。孔心边距统一，均布，输出节距、名义切割总长与净面积。无刀补、无引线。
2. caxa_query 按页、图层、类型和文字筛选。caxa_edit 只生成新规范。例子为 [{"action":"move","ids":["H0_0"],"delta":[2,0]}]。阵列 count 为新增份数，name 是 ID 前缀。旋转为逆时针角度，镜像以 origin 为基准。文字仅移动锚点，不翻转字形。替换实体须同 ID。操作后检查 caxa_compare 的字段变化。
3. caxa_contour 明确指定外框、孔 ID、厚度和密度。圆的面积精确计算，距离与相交采用 512 边形近似。近切状态请人工复核。caxa_tolerance_stack 按极值法做一维链，lower 和 upper 为相对公称值的有符号偏差，减环 sign=-1。示例见 tests/check.py。
4. caxa_plan 验证毫米、页号、边框、实体、BOM、端子和几何问题。caxa_preview 按页预览。caxa_export 使用同一 spec 和最新 digest，落盘到随机新目录。每页独立 DXF，审核 PDF 合并。audit.json 保存回读句柄、类型、层和产物哈希，checks.json 保存风险。PDF 仅供审阅，模型按 1:1 绘制，不含原生纸空间打印配置。
5. 旧图先将可信文本 DXF 副本置于工作区顶层。caxa_inspect_dxf 可查块属性及句柄。caxa_extract_dxf 用 sha256、handles、delta 提取 XY 毫米线、圆、圆弧、等宽为零且无凸度的轻量多段线和基础文字。空选集表示全部模型实体。抽取会重建图框和样式，无法保留源图全部语义。caxa_compare_dxf 限同源句柄，最多每组返回 500 项，元数据也可能引起变化。

## 使用边界

- 仅处理可信本地文件。限文本 DXF 8 MB，UTF-8 或 GB18030。无解析器进程隔离，不用于外部上传服务。工作区应只允许本人写入，禁用共享、映射盘及链接。读取图纸内容会将所选数据返回 MCP 宿主，保密图纸需检查宿主策略。
- 规范最多 12 页，每页 2000 实体，总计 20000 点。A0 至 A4，左下原点，绘图区 x 从 12 到宽减 12，y 从 30 到高减 12。圆弧按整圆预检。文字框为估计值，标注越界和碰撞仍需逐页复查。预览需本地中文字体。不会自动维护几何约束、标注关联、孔表或标题数据。编辑孔位后应同步更新说明并复算。
- 原始装配输入按每个实例一个文本代号统计，非 CAXA 原生气泡。电气示例包含显式端子锚点与跨页配对。无 DWG、OCR、GD&T 或国标合规认证。禁止将样例直接当生产依据。
- 支持的页面附带 .eap 实验数据，不能直接改扩展名作为 EXB。见 docs/API_AUDIT.zh-CN.md。
