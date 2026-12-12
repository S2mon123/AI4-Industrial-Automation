using System.Text.Json;

namespace UpperComputerStarter;

internal sealed class DemoForm : Form
{
    readonly Label status = new() {Dock=DockStyle.Fill, AutoSize=false, Padding=new Padding(20)};
    readonly System.Windows.Forms.Timer refresh = new() {Interval=200};

    public DemoForm(string path)
    {
        Text="DEMO 回环状态";
        Size=new Size(530,300);
        Controls.Add(status);
        refresh.Tick += (_,_) => {
            status.Text="未知";
            try {
                using var file = new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite | FileShare.Delete);
                using var doc=JsonDocument.Parse(file);
                var data=doc.RootElement;
                if(data.GetProperty("quality").GetString()!="ok") return;
                var age=DateTimeOffset.UtcNow-data.GetProperty("at").GetDateTimeOffset();
                if(age.TotalSeconds < 0 || age.TotalSeconds >= 1) return;
                var signals=data.GetProperty("signals");
                status.Text=$"就绪 {signals.GetProperty("Ready")}    故障 {signals.GetProperty("Fault")}\n"+
                    $"请求 {signals.GetProperty("Request1")}    传输 {data.GetProperty("transport")}\n"+
                    $"接受 {signals.GetProperty("Accepted1")}    结果 {signals.GetProperty("Result1")}\n"+
                    $"阶段 {data.GetProperty("phase")}";
            } catch (Exception e) when (e is IOException or JsonException or KeyNotFoundException or InvalidOperationException or FormatException or UnauthorizedAccessException) {}
        };
        FormClosed += (_,_) => refresh.Dispose();
        refresh.Start();
    }
}
