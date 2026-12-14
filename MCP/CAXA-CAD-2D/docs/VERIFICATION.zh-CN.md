# 0.5.1 验证范围

- tests/check.py 通过 STDIO 调用 29 项工具，覆盖只读拒绝、源文件摘要、分页和导出核心。
- tests/assembly_test.py 验证 PDF 旋转、裁剪、分层、填充、比例、文字区域摘要及宿主任务交接。
- tests/extra.py 验证接线反例、明细表、注释和 PDF/栅格基础提取。
- tests/release.py 验证 12 种文字定位、旋转和字宽、图层锁定、端子平移、圆角倒角、阵列、图块属性及过期计划。
- tests/host_trial.py --run-local-caxa 使用隔离的临时目录，在实际电子图板中测试新建、重开、修改圆半径 6 至 9 mm、再次保存以及重新读取 EXB。
- tests/panel_trial.py --run-local-caxa 验证 4 个继电器块插入及属性回读，修改 K1 为 K11，再查结果。
- 现场脚本直接测试执行核心，不模拟用户同意弹窗。两个现场脚本需在已登录的交互桌面上运行，使用独立合成数据，仅支持指定版本。测试结果保留在终端报告的临时目录。

已在本机 Windows x64 中文 CAXA 2024 24.0.0.17670 验证。回读图框文字可能从 TEXT 变成 MTEXT，程序标记 REVIEW_REQUIRED。未验证其他 Build、跨机器的 CAXA 安装、EngiAxis 正式分发及 CRX。
