"""Package only our binaries and byte-identical, licensed NuGet runtime assets."""
import asyncio
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tomllib
import xml.etree.ElementTree as ET
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')


async def package(module, build, exe):
    root = ROOT / 'MCP' / module
    version = tomllib.loads((root/'pyproject.toml').read_text())['project']['version']
    source = root / build
    project = next((root/'src').glob('*/*.csproj'))
    if ET.parse(project).findtext('.//Version') != version:
        raise ValueError('Update project version to match pyproject.toml')
    dest = root / 'prebuilt'
    dest.mkdir(exist_ok=True)
    files = [exe, exe+'.config']
    if module.endswith('PLC'):
        files.append('plc_logic_plan.py')
    assets = json.loads((source/'obj/project.assets.json').read_text(encoding='utf-8-sig'))
    packages = {}
    notices = {}
    for package, asset in assets['targets']['net48'].items():
        for item in asset.get('runtime', {}):
            name = Path(item).name
            if not name.endswith('.dll') or not (source/name).is_file():
                continue
            if not name.startswith(('System.', 'Microsoft.', 'ModelContextProtocol.')):
                raise ValueError(name)
            sub = assets['libraries'][package]['path']
            folder = next(Path(cache)/sub for cache in assets['packageFolders'] if (Path(cache)/sub/item).is_file())
            if digest(folder/item) != digest(source/name):
                raise ValueError('Unexpected runtime bytes: '+name)
            spec = ET.parse(next(folder.glob('*.nuspec')))
            license_id = spec.findtext('.//{*}license')
            if license_id not in ('MIT', 'Apache-2.0'):
                raise ValueError(package)
            packages[name] = {'package':package, 'license':license_id, 'copyright':spec.findtext('.//{*}copyright')}
            for notice in folder.glob('*NOTICE*.TXT'):
                notices.setdefault(notice.read_text(encoding='utf-8-sig'), []).append(package)
            files.append(name)
    if set(source.glob('*.dll')) != {source/n for n in packages}:
        raise ValueError('Unaccounted runtime library')
    for name in files:
        shutil.copyfile(source/name, dest/name)
    mit = (root/'LICENSE').read_text().split('Permission is hereby', 1)[1]
    licenses = 'Microsoft runtime packages: MIT\n© Microsoft Corporation. All rights reserved.\n\nPermission is hereby'+mit
    licenses += '\nModelContextProtocol packages: © Model Context Protocol a Series of LF Projects, LLC.\n'+(ROOT/'tools/Apache-2.0.txt').read_text()
    for text, owners in notices.items():
        licenses += '\n' + ', '.join(owners) + '\n' + text
    (dest/'NOTICES.txt').write_text(licenses, encoding='utf-8', newline='\n')
    files.append('NOTICES.txt')
    if {p.name for p in dest.iterdir()} != set(files):
        raise ValueError('Unlisted files in prebuilt')
    async with asyncio.timeout(25):
        async with stdio_client(StdioServerParameters(command=str(dest/exe), cwd=str(dest))) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
    if len(tools) != (32 if module.endswith('PLC') else 6):
        raise ValueError('Review changed native tool set')
    dump(root/'tools.json', [t.model_dump(by_alias=True, exclude_none=True) for t in sorted(tools,key=lambda t:t.name)])
    dump(root/'bridge.json', {'version':version,'platform':'win-x64/net48','executable':exe, 'packages':packages,
        'sha256':{name:digest(dest/name) for name in files},'tools_sha256':digest(root/'tools.json')})
    print(module, len(tools), len(packages), sum(p.stat().st_size for p in dest.iterdir()))


async def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--module', choices=('Siemens-TIA-PLC', 'Siemens-TIA-HMI'), action='append')
    selected = cli.parse_args().module or ['Siemens-TIA-PLC', 'Siemens-TIA-HMI']
    if 'Siemens-TIA-PLC' in selected:
        await package('Siemens-TIA-PLC', 'runtime/v21', 'SiemensPlcMcp.exe')
    if 'Siemens-TIA-HMI' in selected:
        await package('Siemens-TIA-HMI', 'runtime', 'TiaHmiMcp.exe')


if __name__ == '__main__':
    asyncio.run(main())
