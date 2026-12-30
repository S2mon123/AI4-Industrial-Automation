# PCSCHEMATIC Automation · EngiAxis IA 候选模块

独立解压到可写目录。Python 3.12 x64 创建虚拟环境，安装 requirements.txt，执行 python verify.py。用绝对路径配置 python -u start_mcp.py，指定 PCSCHEMATIC_MCP_WORKSPACE 为本地可信图纸目录。只读工具不会打开现场工程或调用 COM。

- pcschematic_health 检查工作区和可选安装证据。
- pcschematic_project 以文件名读取 V20 UTF-8 文本 PRO，返回摘要、页号、符号和记录计数。
- pcschematic_page 用相同摘要、从 1 起的页序和分页参数读取逐笔坐标或实例。instances=true 可见端子匹配数。
- pcschematic_records 读取指定类型的原始记录与行号。

人工离线重绘可运行 python redraw.py "源图.PRO" "不存在的输出目录"。每页从空文档生成独立 DXF 和逐笔 JSON。只解析项目内嵌定义。位置按千分之一毫米，角度按十分之一度推定。优先用端子吻合数选旋转与镜像。图层为记录数值推定，隐藏标记及图框状态候选移至关闭的 HIDDEN_ 层。字形、对齐、线型、填充、图框变量、外部对象、动态交叉引用和电气语义没有完整还原，需与原软件逐页复核。未解析或不确定项不可当成生产图。仅接受可信本地项目。

安装证据接口参考 S2mon123/AI_CAE_Automation 的 6e4ef2acdc61970b0abb814899c60651e971496a，独立实现记录读取与图形展开。无 SDK、图库、客户图纸或机器路径配置。依赖 mcp 与 ezdxf 由本地环境安装。本模块未在 EngiAxis 正式客户端加载。
