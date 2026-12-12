using System.Drawing;

namespace UpperComputerStarter;

internal sealed class MainForm : Form
{
    private static readonly Color Navy = Color.FromArgb(24, 40, 58);
    private static readonly Color Green = Color.FromArgb(24, 102, 66);
    private static readonly Color Rust = Color.FromArgb(151, 51, 34);
    private static readonly Color Muted = Color.FromArgb(85, 99, 114);

    private readonly Label fixture = MakeLabel("");
    private readonly Label chamber = MakeLabel("");
    private readonly Label fault = MakeLabel("");
    private readonly Label refreshed = MakeLabel("");

    public MainForm()
    {
        Text = "设备监视 · 模拟";
        Size = new Size(830, 420);
        MinimumSize = new Size(720, 340);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.FromArgb(241, 245, 249);

        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4, Padding = new Padding(24) };
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 64));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 40));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 52));

        var heading = MakeLabel(Text);
        heading.Font = new Font(heading.Font.FontFamily, 19, FontStyle.Bold);
        layout.Controls.Add(heading, 0, 0);
        var indicators = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 1 };
        for (int i = 0; i < 3; i++)
            indicators.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100f / 3));
        indicators.Controls.Add(Card("工位光电", fixture), 0, 0);
        indicators.Controls.Add(Card("箱内光电", chamber), 1, 0);
        indicators.Controls.Add(Card("设备故障", fault), 2, 0);
        layout.Controls.Add(indicators, 0, 1);

        refreshed.ForeColor = Muted;
        layout.Controls.Add(refreshed, 0, 2);
        var actions = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false };
        AddAction(actions, "模拟有料", StatusSnapshot.Loaded);
        AddAction(actions, "模拟故障", StatusSnapshot.Failed);
        AddAction(actions, "恢复空闲", StatusSnapshot.Empty);
        layout.Controls.Add(actions, 0, 3);
        Controls.Add(layout);
        ShowStatus(StatusSnapshot.Empty());
    }

    private static Label MakeLabel(string text) => new()
    {
        Text = text, ForeColor = Navy, Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleLeft
    };

    private static Control Card(string title, Label value)
    {
        var panel = new TableLayoutPanel
        {
            Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 2, BackColor = Color.White, Padding = new Padding(14),
        };
        panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 35));
        panel.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        panel.Controls.Add(MakeLabel(title), 0, 0);
        value.Font = new Font(value.Font.FontFamily, 17, FontStyle.Bold);
        panel.Controls.Add(value, 0, 1);
        return panel;
    }

    private void AddAction(FlowLayoutPanel panel, string text, Func<StatusSnapshot> snapshot)
    {
        var button = new Button { Text = text, Width = 135, Height = 40, Margin = new Padding(0, 4, 12, 0) };
        button.Click += (_, _) => ShowStatus(snapshot());
        panel.Controls.Add(button);
    }

    private void ShowStatus(StatusSnapshot snapshot)
    {
        SetIndicator(fixture, snapshot.FixturePresent, "有料", "空位", Green);
        SetIndicator(chamber, snapshot.ChamberOccupied, "有料", "空箱", Green);
        SetIndicator(fault, snapshot.Fault, "故障", "正常", Rust);
        refreshed.Text = $"最后更新  {snapshot.ReadAt:HH:mm:ss}";
    }

    private static void SetIndicator(Label target, bool? value, string positive, string negative, Color active)
    {
        target.Text = value switch { true => positive, false => negative, null => "未知" };
        target.ForeColor = value switch { true => active, false => Navy, null => Muted };
    }
}
