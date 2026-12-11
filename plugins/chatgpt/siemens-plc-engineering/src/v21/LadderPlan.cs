using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

namespace SiemensPlcMcp;

internal sealed class LadPlan
{
    public int Version { get; set; }
    public string Plc { get; set; } = "";
    public string? Station { get; set; }
    public string? CatalogCpu { get; set; }
    public bool ReplaceBlocks { get; set; }
    public bool CompileHardware { get; set; } = true;
    public List<LadTag> Tags { get; set; } = new();
    public List<LadNode> Network { get; set; } = new();
    public List<NativeDocument> Documents { get; set; } = new();
    public List<LadBlock> Blocks { get; set; } = new();
}
internal sealed class LadTag
{
    public string Name { get; set; } = "";
    public string Type { get; set; } = "Bool";
    public string Address { get; set; } = "";
}
internal sealed class LadNode
{
    public string Id { get; set; } = "";
    public string Device { get; set; } = "";
    public string? Interface { get; set; }
    public string Subnet { get; set; } = "";
    public string Ip { get; set; } = "";
    public string Mask { get; set; } = "";
    public string? PnName { get; set; }
    public string? IoSystem { get; set; }
    public string? Controller { get; set; }
    public int? IoConnectorIndex { get; set; }
    public int? IoControllerIndex { get; set; }
}
internal sealed class NativeDocument
{
    public string Path { get; set; } = "";
    public string Kind { get; set; } = "block";
}
internal sealed class LadBlock
{
    public string Name { get; set; } = "";
    public string Kind { get; set; } = "fc";
    public Dictionary<string, string> Inputs { get; set; } = new();
    public Dictionary<string, string> Outputs { get; set; } = new();
    public Dictionary<string, string> Temps { get; set; } = new();
    public Dictionary<string, string> Statics { get; set; } = new();
    public List<LadRung> Rungs { get; set; } = new();
}
internal sealed class LadRung
{
    public string? Title { get; set; }
    public List<List<LadContact>> Branches { get; set; } = new();
    public string Action { get; set; } = "coil";
    public string Target { get; set; } = "";
    public string? Timer { get; set; }
    public int Milliseconds { get; set; }
}
internal sealed class LadContact
{
    public string Tag { get; set; } = "";
    public bool Closed { get; set; }
    public int? EqualsValue { get; set; }
}

internal static class LadderPlan
{
    private static readonly Regex IdentifierPattern = new(@"^[\p{L}_][\p{L}\p{Nd}_]{0,63}$");
    private static readonly Regex AddressPattern = new(@"^%([IQM])([BWD]?)(\d{1,5})(?:\.([0-7]))?$");
    private static readonly Regex IPv4 = new(@"^(0|[1-9]\d{0,2})(\.(0|[1-9]\d{0,2})){3}$");
    internal static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        WriteIndented = true
    };

    internal static LadPlan Load(string path)
    {
        var plan = JsonSerializer.Deserialize<LadPlan>(File.ReadAllText(path), JsonOptions)
            ?? throw new InvalidDataException("Empty LAD plan.");
        Validate(plan);
        foreach (var document in plan.Documents)
            DocumentPath(path, document.Path);
        return plan;
    }

    internal static string DocumentPath(string planPath, string path)
    {
        if (Path.IsPathRooted(path) || path.IndexOf(':') >= 0)
            throw new InvalidDataException("Native documents must be relative to the plan: " + path);
        var root = Path.GetDirectoryName(Path.GetFullPath(planPath))!.TrimEnd(Path.DirectorySeparatorChar)
            + Path.DirectorySeparatorChar;
        var full = Path.GetFullPath(Path.Combine(root, path));
        if (!full.StartsWith(root, StringComparison.OrdinalIgnoreCase) ||
            !full.EndsWith(".s7dcl", StringComparison.OrdinalIgnoreCase) || !File.Exists(full))
            throw new InvalidDataException("Missing or out-of-scope .s7dcl: " + path);
        return full;
    }

    internal static void Validate(LadPlan plan)
    {
        if (plan.Version != 1 || string.IsNullOrWhiteSpace(plan.Plc))
            throw new InvalidDataException("Version=1 and an explicit PLC software name are required.");
        if (plan.CatalogCpu != null && (string.IsNullOrWhiteSpace(plan.Station) ||
            !plan.CatalogCpu.StartsWith("OrderNumber:", StringComparison.Ordinal)))
            throw new InvalidDataException("Fresh projects need an explicit station and OrderNumber catalog identifier.");
        if (plan.Blocks.Count == 0 && plan.Documents.Count == 0 && plan.Network.Count == 0)
            throw new InvalidDataException("The plan does not configure any blocks or network nodes.");

        var tags = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var occupied = new HashSet<(char, int)>();
        foreach (var tag in plan.Tags)
        {
            Identifier(tag.Name);
            var m = AddressPattern.Match(tag.Address);
            if (!m.Success || !tags.TryAddCompat(tag.Name, tag.Type))
                throw new InvalidDataException("Invalid address or duplicate tag: " + tag.Name);
            string width = tag.Type switch
            {
                "Bool" => "", "Byte" => "B", "Word" or "Int" => "W", "DInt" => "D",
                _ => throw new InvalidDataException("Unsupported tag type: " + tag.Type)
            };
            if (m.Groups[2].Value != width || (width.Length == 0) != m.Groups[4].Success)
                throw new InvalidDataException("Address width and type disagree: " + tag.Name);
            var offset = int.Parse(m.Groups[3].Value, CultureInfo.InvariantCulture) * 8;
            var size = width switch { "B" => 8, "W" => 16, "D" => 32, _ => 1 };
            if (size == 1) offset += int.Parse(m.Groups[4].Value, CultureInfo.InvariantCulture);
            for (var i = offset; i < offset + size; i++)
                if (!occupied.Add((m.Groups[1].Value[0], i)))
                    throw new InvalidDataException("Address overlap: " + tag.Name);
        }

        var blocks = new Dictionary<string, LadBlock>(StringComparer.OrdinalIgnoreCase);
        foreach (var block in plan.Blocks)
        {
            Identifier(block.Name);
            if (!blocks.TryAddCompat(block.Name, block) || block.Kind is not ("fc" or "fb" or "ob"))
                throw new InvalidDataException("Duplicate block or unsupported kind: " + block.Name);
        }
        foreach (var block in plan.Blocks) ValidateBlock(block, tags, blocks, plan.Tags);
        var visited = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var block in plan.Blocks) _ = Visit(block, blocks, visited, names).ToList();
        var docs = new HashSet<string>(blocks.Keys, StringComparer.OrdinalIgnoreCase);
        var sawBlock = false;
        foreach (var doc in plan.Documents)
        {
            if (doc.Kind is not ("type" or "block") || (doc.Kind == "type" && sawBlock)
                || !docs.Add(Path.GetFileNameWithoutExtension(doc.Path)))
                throw new InvalidDataException("Document names must be unique and type documents must precede blocks.");
            sawBlock |= doc.Kind == "block";
        }
        ValidateNetwork(plan.Network);
    }

    private static bool TryAddCompat<T>(this Dictionary<string, T> map, string key, T value)
    {
        if (map.ContainsKey(key)) return false;
        map.Add(key, value);
        return true;
    }

    private static void ValidateBlock(LadBlock block, Dictionary<string, string> tags,
        Dictionary<string, LadBlock> blocks, List<LadTag> physicalTags)
    {
        if (block.Rungs.Count == 0 || (block.Kind != "fb" && block.Statics.Count != 0) ||
            (block.Kind == "ob" && (block.Inputs.Count != 0 || block.Outputs.Count != 0)))
            throw new InvalidDataException("Invalid interface or empty program: " + block.Name);
        var locals = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var local in block.Inputs.Concat(block.Outputs).Concat(block.Temps).Concat(block.Statics))
        {
            Identifier(local.Key);
            if (!locals.TryAddCompat(local.Key, local.Value) ||
                (local.Value is not ("Bool" or "Byte" or "Int" or "Word" or "DInt" or "IEC_TIMER")))
                throw new InvalidDataException("Duplicate or invalid declaration: " + local.Key);
        }
        string Resolve(string symbol)
        {
            var isLocal = symbol.StartsWith("#", StringComparison.Ordinal);
            var name = isLocal ? symbol.Substring(1) : symbol;
            Identifier(name);
            if (!(isLocal ? locals : tags).TryGetValue(name, out var type))
                throw new InvalidDataException("Undefined operand " + symbol + " in " + block.Name);
            return type;
        }
        var normalOutputs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var timers = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var rung in block.Rungs)
        {
            if (rung.Title != null && (rung.Title.Length > 200 || rung.Title.Any(char.IsControl)))
                throw new InvalidDataException("Network title must be a single line of at most 200 characters.");
            if (rung.Branches.Count > 1 && rung.Branches.Any(b => b.Count == 0))
                throw new InvalidDataException("An empty parallel branch would bypass the other contacts.");
            foreach (var contact in rung.Branches.SelectMany(b => b))
            {
                string type = Resolve(contact.Tag);
                if (contact.EqualsValue is int number)
                {
                    bool fits = type switch
                    {
                        "Byte" => number >= 0 && number <= 255,
                        "Word" => number >= 0 && number <= 65535,
                        "Int" => number >= short.MinValue && number <= short.MaxValue,
                        "DInt" => true, _ => false
                    };
                    if (!fits || contact.Closed) throw new InvalidDataException("Invalid equality comparison: " + contact.Tag);
                }
                else if (type != "Bool") throw new InvalidDataException("Contacts require Bool: " + contact.Tag);
            }
            if (rung.Action == "call")
            {
                Identifier(rung.Target);
                if (blocks.TryGetValue(rung.Target, out var target) &&
                    (target.Kind != "fc" || target.Inputs.Count + target.Outputs.Count != 0))
                    throw new InvalidDataException("A generated call needs a parameterless FC: " + rung.Target);
            }
            else
            {
                if (rung.Action is not ("coil" or "set" or "reset") || Resolve(rung.Target) != "Bool")
                    throw new InvalidDataException("Invalid coil or non-Bool target: " + rung.Target);
                if (physicalTags.Any(t => string.Equals(t.Name, rung.Target, StringComparison.OrdinalIgnoreCase) && t.Address.StartsWith("%I", StringComparison.Ordinal)))
                    throw new InvalidDataException("Input tag is not writable: " + rung.Target);
                if (rung.Target.StartsWith("#") && block.Inputs.Keys.Contains(rung.Target.Substring(1), StringComparer.OrdinalIgnoreCase))
                    throw new InvalidDataException("Input parameter is not writable: " + rung.Target);
                if (rung.Action == "coil" && !normalOutputs.Add(rung.Target))
                    throw new InvalidDataException("More than one normal coil writes " + rung.Target + " in " + block.Name);
            }
            if (rung.Timer != null)
            {
                if (rung.Action != "coil" || !rung.Timer.StartsWith("#") ||
                    !block.Statics.TryGetValue(rung.Timer.Substring(1), out string? timerType) ||
                    timerType != "IEC_TIMER" || rung.Milliseconds <= 0 ||
                    block.Kind != "fb" || !timers.Add(rung.Timer))
                    throw new InvalidDataException("TON requires one unique FB static IEC_TIMER, positive milliseconds and a normal coil.");
            }
            else if (rung.Milliseconds != 0) throw new InvalidDataException("Milliseconds requires a TON timer.");
        }
    }

    private static void ValidateNetwork(List<LadNode> nodes)
    {
        var byId = new Dictionary<string, LadNode>(StringComparer.OrdinalIgnoreCase);
        var ipAndDevice = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var node in nodes)
        {
            Identifier(node.Id);
            if (!byId.TryAddCompat(node.Id, node) || string.IsNullOrWhiteSpace(node.Device) ||
                string.IsNullOrWhiteSpace(node.Subnet) || !ipAndDevice.Add(node.Ip) ||
                !ipAndDevice.Add(node.Device + "/" + node.Interface))
                throw new InvalidDataException("Duplicate or incomplete network node: " + node.Id);
            var ip = AddressValue(node.Ip);
            var mask = AddressValue(node.Mask);
            var host = ip & ~mask;
            if (mask == 0 || ((~mask & (~mask + 1)) != 0) || host == 0 || host == ~mask)
                throw new InvalidDataException("Invalid host address or subnet mask: " + node.Id);
            if (node.PnName != null && !Regex.IsMatch(node.PnName, @"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"))
                throw new InvalidDataException("Use a lowercase single-label PROFINET name: " + node.Id);
            if (node.IoSystem != null && node.Controller != null)
                throw new InvalidDataException("A plan node cannot simultaneously declare a controller and its parent IO system.");
        }
        var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var node in nodes)
        {
            if (node.PnName != null && !names.Add(node.Subnet + "/" + node.PnName))
                throw new InvalidDataException("Duplicate PROFINET name on subnet: " + node.PnName);
            if (node.Controller != null && (!byId.TryGetValue(node.Controller, out var parent) ||
                parent.IoSystem == null || node.Subnet != parent.Subnet || node.Mask != parent.Mask ||
                (AddressValue(node.Ip) & AddressValue(node.Mask)) != (AddressValue(parent.Ip) & AddressValue(parent.Mask))))
                throw new InvalidDataException("IO device requires a configured controller on the same subnet: " + node.Id);
        }
    }

    private static uint AddressValue(string value)
    {
        if (!IPv4.IsMatch(value) || !System.Net.IPAddress.TryParse(value, out var ip))
            throw new InvalidDataException("Expected dotted IPv4 address: " + value);
        return ip.GetAddressBytes().Aggregate(0u, (sum, part) => (sum << 8) | part);
    }

    private static void Identifier(string value)
    {
        if (!IdentifierPattern.IsMatch(value))
            throw new InvalidDataException("Invalid Siemens identifier: " + value);
    }

    internal static IEnumerable<LadBlock> Order(LadPlan plan)
    {
        var all = plan.Blocks.ToDictionary(b => b.Name, StringComparer.OrdinalIgnoreCase);
        var done = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var active = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var block in plan.Blocks)
            foreach (var ordered in Visit(block, all, done, active))
                yield return ordered;
    }

    private static IEnumerable<LadBlock> Visit(LadBlock block, Dictionary<string, LadBlock> all,
        HashSet<string> done, HashSet<string> active)
    {
        if (done.Contains(block.Name)) yield break;
        if (!active.Add(block.Name)) throw new InvalidDataException("Recursive FC call: " + block.Name);
        foreach (var rung in block.Rungs)
            if (rung.Action == "call" && all.TryGetValue(rung.Target, out var child))
                foreach (var before in Visit(child, all, done, active)) yield return before;
        active.Remove(block.Name);
        done.Add(block.Name);
        yield return block;
    }

    internal static void Emit(LadPlan plan, DirectoryInfo output)
    {
        output.Create();
        foreach (var block in Order(plan))
        {
            var header = block.Kind switch { "ob" => "ORGANIZATION_BLOCK", "fb" => "FUNCTION_BLOCK", _ => "FUNCTION" };
            var outText = new StringBuilder();
            var resources = new StringBuilder("MultiLingualTexts:\n");
            outText.AppendLine("{ S7_Optimized := \"TRUE\"; S7_PreferredLanguage := \"LAD\"; S7_Version := \"0.1\" }");
            outText.AppendLine(header + " " + Symbol(block.Name) + (block.Kind == "fc" ? " : Void" : ""));
            Declarations(outText, "VAR_INPUT", block.Inputs);
            Declarations(outText, "VAR_OUTPUT", block.Outputs);
            Declarations(outText, "VAR_TEMP", block.Temps);
            Declarations(outText, "VAR", block.Statics);
            for (var i = 0; i < block.Rungs.Count; i++)
                EmitRung(outText, resources, block, plan, block.Rungs[i], i + 1);
            outText.AppendLine("END_" + header);
            WriteNew(output, block.Name + ".s7dcl", outText.ToString());
            if (block.Rungs.Any(r => r.Title != null))
                WriteNew(output, block.Name + ".s7res", resources.ToString());
        }
    }

    private static void EmitRung(StringBuilder sd, StringBuilder resources, LadBlock block,
        LadPlan plan, LadRung rung, int i)
    {
        var id = "MLC_N" + i.ToString(CultureInfo.InvariantCulture);
        sd.AppendLine(rung.Title == null ? "    { S7_Language := \"LAD\" }" :
            "    { S7_Language := \"LAD\"; S7_NetworkTitle := \"" + id + "\" }");
        if (rung.Title != null)
            resources.AppendLine("  - id: " + id).AppendLine("    en-US: '" + rung.Title.Replace("'", "''") + "'")
                .AppendLine("    zh-CN: '" + rung.Title.Replace("'", "''") + "'");
        sd.AppendLine("    NETWORK");
        sd.AppendLine("        RUNG wire#powerrail");
        if (rung.Branches.Count > 0)
            foreach (var contact in rung.Branches[0]) EmitContact(sd, contact, block, plan);
        if (rung.Branches.Count > 1) sd.AppendLine("            wire#w1");
        if (rung.Timer != null)
            sd.AppendLine("            " + rung.Timer + ".TON( pt := T#" + rung.Milliseconds.ToString(CultureInfo.InvariantCulture) + "ms, et => )");
        var op = rung.Action switch
        {
            "coil" => "Coil", "set" => "S_Coil", "reset" => "R_Coil", _ => ""
        };
        sd.AppendLine("            " + (rung.Action == "call" ? Symbol(rung.Target) + "()" : op + "( " + Symbol(rung.Target) + " )"));
        sd.AppendLine("        END_RUNG");
        foreach (var branch in rung.Branches.Skip(1))
        {
            sd.AppendLine("        RUNG wire#powerrail");
            foreach (var contact in branch) EmitContact(sd, contact, block, plan);
            sd.AppendLine("        END_RUNG wire#w1");
        }
        sd.AppendLine("    END_NETWORK");
    }

    private static void EmitContact(StringBuilder sd, LadContact contact, LadBlock block, LadPlan plan)
    {
        string operand = Symbol(contact.Tag);
        if (contact.EqualsValue is int number)
        {
            string type = contact.Tag.StartsWith("#")
                ? block.Inputs.Concat(block.Outputs).Concat(block.Temps).Concat(block.Statics)
                    .Single(t => string.Equals(t.Key, contact.Tag.Substring(1), StringComparison.OrdinalIgnoreCase)).Value
                : plan.Tags.Single(t => string.Equals(t.Name, contact.Tag, StringComparison.OrdinalIgnoreCase)).Type;
            sd.AppendLine("            { S7_Templates := \"SrcType := " + type + "\" }");
            sd.AppendLine("            EQ_Contact( in1 := " + operand + ", in2 := " + number.ToString(CultureInfo.InvariantCulture) + " )");
        }
        else sd.AppendLine("            " + (contact.Closed ? "I_Contact" : "Contact") + "( " + operand + " )");
    }

    private static string Symbol(string name) => name.StartsWith("#") ? name : "\"" + name + "\"";

    private static void Declarations(StringBuilder sd, string section, Dictionary<string, string> declarations)
    {
        if (declarations.Count == 0) return;
        sd.AppendLine("    " + section);
        foreach (var decl in declarations)
            sd.AppendLine("        " + decl.Key + " : " + decl.Value + ";");
        sd.AppendLine("    END_VAR");
    }

    private static void WriteNew(DirectoryInfo dir, string file, string text)
    {
        using var stream = new FileStream(Path.Combine(dir.FullName, file), FileMode.CreateNew);
        using var writer = new StreamWriter(stream, new UTF8Encoding(false));
        writer.Write(text);
    }
}

