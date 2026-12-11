"""Build a flat WinForms project against dependencies from a local release."""
import argparse
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="folder containing .cs and .resx files")
    parser.add_argument("release", type=Path, help="folder containing the program's local dependency DLLs")
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument("--name", default="PLCUpperComputer")
    parser.add_argument("--framework", default="net10.0-windows")
    args = parser.parse_args()
    source, release, output = (p.resolve() for p in (args.source, args.release, args.output))
    if output.is_relative_to(source) or output.is_relative_to(release):
        parser.error("use an output directory outside the source and release")
    if not args.name.isidentifier() or not args.framework.startswith("net") or not args.framework.endswith("-windows"):
        parser.error("invalid name or WinForms target framework")
    inputs = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() in {".cs", ".resx"})
    if not any(p.suffix == ".cs" for p in inputs):
        parser.error("source folder has no C# files")
    dependencies = [p for p in release.glob("*.dll") if p.name.lower() != f"{args.name}.dll".lower()]
    if not dependencies:
        parser.error("release folder has no dependency DLLs")
    output.mkdir(parents=True, exist_ok=False)
    stage = output / "source"
    stage.mkdir()
    for item in inputs:
        shutil.copy2(item, stage / item.name)
    project = ET.Element("Project", Sdk="Microsoft.NET.Sdk")
    props = ET.SubElement(project,"PropertyGroup")
    for key,value in {"OutputType":"WinExe","TargetFramework":args.framework,"UseWindowsForms":"true",
                      "ImplicitUsings":"enable","Nullable":"enable","RootNamespace":args.name,
                      "AssemblyName":args.name}.items():
        ET.SubElement(props,key).text = value
    refs = ET.SubElement(project,"ItemGroup")
    for dll in sorted(dependencies):
        ref = ET.SubElement(refs,"Reference",Include=dll.stem)
        ET.SubElement(ref,"HintPath").text = str(dll)
        ET.SubElement(ref,"Private").text = "true"
    build = stage / (args.name + ".csproj")
    ET.indent(project)
    ET.ElementTree(project).write(build,encoding="utf-8",xml_declaration=True)
    subprocess.run(["dotnet","build",str(build),"-c","Release","-o",str(output/"release")],check=True)


if __name__ == "__main__":
    main()
