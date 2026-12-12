using System;
using System.IO;
using SiemensPlcMcp;

var plan = LadderPlan.Load(args[0]);
var output = Directory.CreateTempSubdirectory("Demo-render-");
try {
    LadderPlan.Emit(plan,output);
    if(!File.Exists(Path.Combine(output.FullName,"Main.s7dcl")) || !File.Exists(Path.Combine(output.FullName,"Main.s7res")))
        throw new InvalidDataException("Missing generated LAD resources.");
    Console.WriteLine("PASS V21 C# plan validation and LAD source emission (no TIA compiler).");
} finally { output.Delete(true); }
