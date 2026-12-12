namespace UpperComputerStarter;

internal sealed record StatusSnapshot(bool? FixturePresent, bool? ChamberOccupied, bool? Fault, DateTimeOffset ReadAt)
{
    public static StatusSnapshot Empty() => new(false, false, false, DateTimeOffset.Now);
    public static StatusSnapshot Loaded() => new(true, true, false, DateTimeOffset.Now);
    public static StatusSnapshot Failed() => new(null, null, true, DateTimeOffset.Now);
}
