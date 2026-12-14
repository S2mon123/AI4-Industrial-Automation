# 矢量装配图重建

把可信本地 PDF 放到工作区顶层。先运行 caxa_assembly_plan，传 filename 和从 1 开始的 page。检查页面尺寸、旋转、颜色、线条、填充和 limitations。源 PDF 里的文字可能是字体、图像或字形轮廓。此工具保留矢量笔画，不执行 PDF 内的动作，不执行 OCR。

caxa_assembly_export 需要 sandbox_write 和本机确认，传相同的 filename、page、返回的 sha256 和 scale。默认 scale=1 表示纸面毫米。图签比例不能证明整个 PDF 是按模型尺寸出图。若需用指定尺寸校准，scale 为已知实际长度除以该段纸面长度。多个视图比例不一致时应保留纸面版并分别复核。

工作目录生成 assembly.dxf、report.json、paths.csv 和 cells.json。图层名取自颜色，原 CAD 图层名、图块、参数化零件、关联尺寸及装配约束无法从绘制路径恢复。host_input 可直接作为 caxa_host_plan 的 filename，审核后使用同样的参数和作业 ID、摘要执行 caxa_host_execute，再用 caxa_host_inventory 或 caxa_host_snapshot 复核。EXB 需要受支持的本机电子图板。客户端工具超时建议 300 秒。

## 文字校对

不传 cells 时所有笔画保持几何。可显式提供文字及匹配区域，或将下方格式保存成原 PDF 完整文件名加 .cells.json 的同目录文件。使用校对文件时给 plan 传 use_sidecar=true，将返回的 zone_digest 传给 export 的 sidecar_digest。页面或文件摘要不符会拒绝替换。报告中保留替换数和每笔句柄。

~~~json
{"sha256":"填写 PDF 的 SHA-256","page":1,"cells":[
  {"lower":[100,80],"upper":[130,86],"text":"轴套","rgb":"00FF00","height":2.5,"factor":0.75,"group":"BOM"}
]}
~~~

坐标为旋转后纸面左下角起算的毫米值，先匹配再缩放。默认中心对齐，可选 left_align。margin 单位毫米，默认为零。仅使用已人工确认、边框与文字颜色可区分的区域。匹配依据是颜色和包围框，框内图形也可能被替换。输出应复核字体、重叠、符号和技术条件。

## 适用边界

支持旋转、矩阵变换、单多边形裁剪、RGB 和灰度线条及简单填充。曲线按 24 段近似。文字操作符、外部对象、复合填充孔洞、透明度、虚线和非支持色彩空间需要人工检查，limitations 非空时不能作为全图完整性证明。扫描件可用 caxa_rebuild 初筛横竖线。输入限可信的单文件 16 MB 以内，单页最多 50,000 条路径，实际 EXB 作业还受 DXF 大小限制。
