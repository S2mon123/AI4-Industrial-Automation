# 依赖与来源台账

该源代码包不附第三方 Python wheel、CAXA SDK、头文件、库、字体文件、厂商模板或客户图纸。外部项目仅调研公开功能范围，未复制其实现。参考 [AutoCAD-MCP](https://github.com/codesknight/AutoCAD-MCP)、[autocad-mcp](https://github.com/MaxShevtcov/autocad-mcp) 和 [CAXA 产品说明](https://cad.caxa.com/pc/function2d)。CRX 接口来自本机安装中的声明和工程配置。

新增 PDF 与图像读取依赖 [pypdf](https://github.com/py-pdf/pypdf) 与 [Pillow](https://github.com/python-pillow/Pillow)。窗口使用本机 tkinter。

运行时直接依赖由用户环境安装，具体版本见 requirements.txt。许可核查入口为 [MCP](https://github.com/modelcontextprotocol/python-sdk)、[Pydantic](https://github.com/pydantic/pydantic)、[ezdxf](https://github.com/mozman/ezdxf)、[NumPy](https://github.com/numpy/numpy)、[Matplotlib](https://github.com/matplotlib/matplotlib)、[Shapely](https://github.com/shapely/shapely)。发布前按实际 wheel 保留版权与许可文件，特别单列 Shapely 所带 GEOS、数值库、字体与间接依赖。不能仅凭顶层包许可判定整个二进制包可商用。

对外发布前另核实 SDK 开发和再分发协议、商标与品牌使用、图纸字体输出、依赖漏洞审查。模块自有代码按 MIT 提供。当前没有厂商背书、签名或商用清权结论。
