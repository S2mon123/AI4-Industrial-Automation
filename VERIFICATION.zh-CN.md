# 2.1.0 公开示例验收

本示例不含客户工程、现场网络或生产配置。以下命令从仓库根目录在 PowerShell 运行。离线脚本使用 Python 3.10+；便携 C# 测试使用 .NET 8 SDK，WinForms Starter 构建使用 .NET 10 SDK。

```powershell
$p = (Resolve-Path .\plugins\chatgpt\siemens-plc-engineering).Path
$h = (Resolve-Path .\plugins\chatgpt\siemens-hmi-design).Path
$u = (Resolve-Path .\plugins\chatgpt\siemens-upper-computer).Path
python -m venv .venv
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $py -m pip install -r "$u\requirements.txt" lxml
& $py "$p\scripts\check_demo_contract.py" $p $h $u
& $py "$p\tests\test_demo_contract.py" $p $h $u
& $py "$p\scripts\test_demo_scan.py"
dotnet run --project "$p\tests\render" -- "$p\examples\v21-lad\offline-example.json"
Push-Location "$p\src\v16"
& $py -m unittest discover -v
Pop-Location
dotnet run --project "$h\tests\interface"
& $py "$h\tests\test_demo_screen.py"
& $py "$u\tests\smoke.py"
& $py "$u\tests\demo_loopback.py"
```

- PLC：Windows 原生验收运行 `plugins/chatgpt/siemens-plc-engineering/scripts/verify-demo.ps1`，核对新 AP21、软硬件编译及原生回读。
- HMI：按 HMI README 在独立 Classic 测试工程中导入候选示例画面；核对符号连接和 WinCC Runtime 的坏质量显示。离线接口测试不能替代此项。
- 上位机：回环演示为单写方、两个一次性请求槽。Windows 上验证 WinForms 窗口时，仅连接独立演示数据；回环完成和真实设备完成不能互换。
