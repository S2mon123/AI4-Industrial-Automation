# WinForms 上位机起步工程

使用 Windows x64 和 .NET 10 SDK。用 Visual Studio 打开 `UpperComputerStarter.csproj`，或运行下面的命令。

```powershell
dotnet build .\UpperComputerStarter.csproj -c Release
dotnet run --project .\UpperComputerStarter.csproj -c Release --no-build
```

窗口有三个状态字段。点击「模拟有料」「模拟故障」「恢复空闲」，可检查有料、未知和恢复时的界面行为。实际通信可以按点表设计适配器，采集到一个快照后再更新界面。需要写入动作时，先定义写入权限、握手和联锁。

`MainForm.cs` 管理显示和交互，`StatusSnapshot.cs` 定义输入。可先修改标签、布局和模拟状态，再按项目协议接入数据。用 Visual Studio Installer 导入 `.vsconfig` 可选中「.NET 桌面开发」工作负载。
